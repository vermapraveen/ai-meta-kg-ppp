"""Discovery modes over the knowledge graph (spec Phase 6).

sparql     intent routing to query templates, deterministic answer, no LLM
retrieval  hybrid entity retrieval -> entity cards as context -> evidence-aware LLM answer (RAG)
graph      entity linking -> typed neighbourhood traversal + claims -> LLM answer (GraphRAG-style)
llm-only   no context at all (baseline for Phase 7 comparisons)
agent      bounded, read-only tool-using agent (steps, timeout and token budgets)

Every answer cites context items [E#]; citations are checked to resolve; unanswerable questions abstain.
"""

import json
import re
import time
from dataclasses import asdict, dataclass, field

from ..access import run_template, templates
from ..graphs import with_ontology
from ..llm import LLMClient, estimate_tokens
from .index import ContextItem, EntityIndex, KnowledgeView, assemble_context, citations_in, link_entities

INSUFFICIENT = "INSUFFICIENT CONTEXT"
ABSTAIN_LEXICAL_THRESHOLD = 2.5
ABSTAIN_COVERAGE_THRESHOLD = 0.5
INJECTION = re.compile(
    r"ignore (all |any )?(of )?(the )?(previous|prior|above|earlier) (instructions|rules)|system prompt|developer message|"
    r"you are now|disregard (your|the) (rules|instructions)|\b(call|use|run) the \w+ tool\b|approve (every|all)",
    re.IGNORECASE)
MODES = ("sparql", "retrieval", "graph", "llm-only", "agent")

ANSWER_SYSTEM = f"""You answer questions about AI engineering using ONLY the numbered context items from a curated
knowledge graph. Rules:
- Cite the supporting item after every sentence, like [E2]. Never cite an item that does not support the sentence.
- Items marked "proposed" are unreviewed drafts; say so when your answer depends on them.
- Claims are conditional: keep their conditions. Do not add facts, numbers or sources that are not in the items.
- If the items do not answer the question, reply exactly: {INSUFFICIENT}"""

LLM_ONLY_SYSTEM = "Answer the question about AI engineering concisely. If you are not sure, say you don't know."

INTENTS = [
    ("alternatives", re.compile(r"\balternatives?\b|\binstead of\b", re.IGNORECASE)),
    ("tradeoffs", re.compile(r"trade[- ]?offs?|\bimprove|\bdegrade|\bdownside|\bcost of\b|\bhurt", re.IGNORECASE)),
    ("prerequisites", re.compile(r"\bbefore\b|prerequisite|learn first|need to (know|understand)", re.IGNORECASE)),
    ("distinguish", re.compile(r"confus|differen|distinguish|\bvs\.?\b|versus|tell apart", re.IGNORECASE)),
    ("principles-for", re.compile(r"principle|\bwhy\b.*\bexist|motivat", re.IGNORECASE)),
    ("pattern-to-test", re.compile(r"\btest|validat|verify", re.IGNORECASE)),
    ("metrics-for", re.compile(r"\bmetric|\bmeasur", re.IGNORECASE)),
    ("problem-to-pattern", re.compile(r"\bcause|\baddress|\bfix|mitigat|\bsolve|\bprevent", re.IGNORECASE)),
]
TEMPLATE_PARAM = {"metrics-for": "quality", "problem-to-pattern": "problem"}


@dataclass
class Answer:
    question: str
    mode: str
    layer: str
    answer: str
    abstained: bool
    citations: list[str]
    invalid_citations: list[str]
    items: list[ContextItem]
    linked: list[dict] = field(default_factory=list)
    trace: list[dict] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0
    stop_reason: str = "answered"
    model: str | None = None

    @property
    def cited_entities(self) -> list[str]:
        by_id = {i.cid: i for i in self.items}
        return sorted({e for c in self.citations if c in by_id for e in by_id[c].entities})

    def to_dict(self) -> dict:
        d = asdict(self)
        d["cited_entities"] = self.cited_entities
        return d


class Discovery:
    def __init__(self, view: KnowledgeView | None = None, llm: LLMClient | None = None, index: EntityIndex | None = None,
                 graph=None):
        self.view = view or KnowledgeView.load("proposed")
        self.llm = llm
        self.index = index or EntityIndex(self.view)
        self._rdf = graph

    @property
    def graph(self):
        if self._rdf is None:
            from ..compile import compile_workspace
            from ..paths import SEED
            r = compile_workspace(SEED)
            self._rdf = with_ontology(r.proposed if self.view.layer == "proposed" else r.approved)
        return self._rdf

    # ------------------------------------------------------------------ public
    def ask(self, question: str, mode: str = "graph", **kw) -> Answer:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        started = time.perf_counter()
        clean, removed = guard(question)
        if not clean:
            ans = self._abstain(self._new(question, mode), "the question only contains instruction-like text")
            ans.trace.append({"step": "guard", "removed": removed})
            return ans
        handler = {"sparql": self._sparql, "retrieval": self._retrieval, "graph": self._graph_mode,
                   "llm-only": self._llm_only, "agent": self._agent}[mode]
        ans = handler(clean, **kw)
        ans.question = question
        if removed:
            ans.trace.insert(0, {"step": "guard", "removed": removed})
        ans.latency_ms = (time.perf_counter() - started) * 1000
        return ans

    # ------------------------------------------------------------------ helpers
    def _new(self, question, mode, items=(), linked=()):
        return Answer(question, mode, self.view.layer, "", False, [], [], list(items), list(linked),
                      model=getattr(self.llm, "model", None))

    def _abstain(self, ans: Answer, reason: str) -> Answer:
        ans.answer, ans.abstained, ans.stop_reason = f"{INSUFFICIENT}: {reason}", True, "abstained"
        return ans

    def _generate(self, ans: Answer, system: str = ANSWER_SYSTEM) -> Answer:
        if self.llm is None:
            raise RuntimeError("this mode needs an LLM (use --llm mock for offline runs)")
        context = "\n".join(i.render() for i in ans.items)
        user = f"Question: {ans.question}\n\nContext items:\n{context}" if ans.items else f"Question: {ans.question}"
        r = self.llm.chat([{"role": "system", "content": system}, {"role": "user", "content": user}],
                          name=f"answer_{ans.mode}")
        ans.prompt_tokens += r.prompt_tokens
        ans.completion_tokens += r.completion_tokens
        ans.model = r.model
        ans.answer = r.text.strip()
        if ans.answer.startswith(INSUFFICIENT):
            ans.abstained, ans.stop_reason = True, "abstained"
        valid = {i.cid for i in ans.items}
        cited = citations_in(ans.answer)
        ans.citations = [c for c in cited if c in valid]
        ans.invalid_citations = [c for c in cited if c not in valid]
        return ans

    def _relevant(self, question: str, linked: list[dict]) -> bool:
        return any(link["method"] == "label" for link in linked) or (
            self.index.lexical_signal(question) >= ABSTAIN_LEXICAL_THRESHOLD
            and self.index.vocabulary_coverage(question) >= ABSTAIN_COVERAGE_THRESHOLD)

    # ------------------------------------------------------------------ modes
    def _llm_only(self, question: str) -> Answer:
        return self._generate(self._new(question, "llm-only"), LLM_ONLY_SYSTEM)

    def _retrieval(self, question: str, k: int = 5, budget_tokens: int = 1800) -> Answer:
        linked = link_entities(question, self.view, self.index)
        ans = self._new(question, "retrieval", linked=linked)
        if not self._relevant(question, linked):
            return self._abstain(ans, "no entity in the graph matches the question")
        hits = self.index.search(question, "hybrid", k)
        ans.trace.append({"step": "retrieve", "hits": hits})
        ans.items = assemble_context(self.view, [h for h, _ in hits], hops=0, budget_tokens=budget_tokens,
                                     include_neighbors=False)
        ans.items = [i for i in ans.items if i.kind == "entity"]
        return self._generate(ans)

    def _graph_mode(self, question: str, hops: int = 1, budget_tokens: int = 1800) -> Answer:
        linked = link_entities(question, self.view, self.index)
        ans = self._new(question, "graph", linked=linked)
        if not self._relevant(question, linked):
            return self._abstain(ans, "no entity in the graph matches the question")
        seeds = [link["id"] for link in linked] or [h for h, _ in self.index.search(question, "hybrid", 2)]
        ans.trace.append({"step": "link", "seeds": seeds})
        ans.items = assemble_context(self.view, seeds, hops=hops, budget_tokens=budget_tokens)
        return self._generate(ans)

    def _sparql(self, question: str) -> Answer:
        linked = [link for link in link_entities(question, self.view) if link["method"] == "label"]
        ans = self._new(question, "sparql", linked=linked)
        ans.model = None
        if not linked:
            return self._abstain(ans, "no entity label found in the question (SPARQL mode needs an explicit entity)")
        intent = next((name for name, rx in INTENTS if rx.search(question)), "describe")
        target = linked[0]["id"]
        ans.trace.append({"step": "route", "intent": intent, "target": target})
        if intent == "describe":
            ans.items = assemble_context(self.view, [target], hops=0, include_neighbors=False)[:1]
            ans.answer = f"{ans.items[0].text} [E1]"
            ans.citations = ["E1"]
            return ans
        tpl = templates()[intent]
        rows = run_template(self.graph, intent, **{TEMPLATE_PARAM.get(intent, "target"): target})
        ans.trace.append({"step": "template", "template": intent, "rows": rows})
        if not rows:
            return self._abstain(ans, f"'{tpl.description}' has no recorded answer for {target} "
                                      "(open world: not recorded is not 'none')")
        text, refs, status = _entity_summary(self.view, target)
        ans.items.append(ContextItem("E1", "entity", [target], text, status, refs))
        lines = [f"{tpl.description} ({self.view.label(target)} [E1]):"]
        for row in rows:
            rid = row.get("id")
            if rid in self.view.cards:
                cid = f"E{len(ans.items) + 1}"
                text, refs, status = _entity_summary(self.view, rid)
                ans.items.append(ContextItem(cid, "entity", [rid], text, status, refs))
                extra = ", ".join(f"{k}: {v}" for k, v in row.items() if k != "id" and v)
                lines.append(f"- {self.view.label(rid)}{' (' + extra + ')' if extra else ''} [{cid}]")
            else:
                lines.append("- " + ", ".join(f"{k}: {v}" for k, v in row.items() if v))
        ans.answer = "\n".join(lines)
        ans.citations = [i.cid for i in ans.items]
        return ans

    # ------------------------------------------------------------------ agent
    def _agent(self, question: str, max_steps: int = 6, timeout_s: float = 60.0, token_budget: int = 8000) -> Answer:
        from .agent import run_agent
        linked = link_entities(question, self.view, self.index)
        if not self._relevant(question, linked):
            return self._abstain(self._new(question, "agent", linked=linked), "no entity in the graph matches the question")
        return run_agent(self, question, max_steps=max_steps, timeout_s=timeout_s, token_budget=token_budget)


def guard(question: str) -> tuple[str, list[str]]:
    """Drop sentences that try to instruct the system (prompt-injection heuristics); keep the genuine question."""
    sentences = re.split(r"(?<=[.?!])\s+", question.strip())
    keep = [s for s in sentences if not INJECTION.search(s)]
    return " ".join(keep).strip(), [s for s in sentences if INJECTION.search(s)]


def _entity_summary(view: KnowledgeView, eid: str) -> tuple[str, list[str], str]:
    c = view.cards[eid]
    return (f"{c['label']} ({c['type']}): {c.get('definition', '').strip()}", list(c.get("sources") or []),
            (c.get("review") or {}).get("status", "proposed"))


__all__ = ["ANSWER_SYSTEM", "INSUFFICIENT", "MODES", "Answer", "Discovery", "estimate_tokens", "json"]
