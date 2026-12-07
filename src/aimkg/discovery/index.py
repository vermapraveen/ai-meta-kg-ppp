"""Layer-aware knowledge view, entity retrieval (lexical / vector / hybrid), entity linking and context assembly."""

import os
import re
from dataclasses import dataclass, field

from ..compile import CompileResult, compile_workspace
from ..inventory import normalize
from ..namespaces import MKG
from ..paths import SEED
from ..retrieval.bm25 import BM25
from ..retrieval.dense import DenseIndex, HashingEncoder
from ..retrieval.fusion import reciprocal_rank_fusion
from ..retrieval.tokenize import tokenize

DOC_FIELDS = ("definition", "context", "problem", "solution", "statement", "rationale", "classification_rationale")
LIST_FIELDS = ("aliases", "forces", "when_not_to_use", "failure_modes", "misconceptions", "consequences", "tradeoffs",
               "symptoms", "causes", "pitfalls", "checks", "cannot_detect")
STOPWORDS = {"a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "do", "does", "for", "from", "how", "i", "if", "in", "into", "is", "it", "its", "me", "my", "of", "on", "or", "should", "so", "than", "that", "the", "their", "them", "then", "there", "these", "this", "to", "use", "used", "using", "was", "we", "what", "when", "where", "which", "who", "why", "will", "with", "would", "you", "your", "about", "explain", "tell", "give", "show", "list"}

RELATION_WORDS = {
    "motivates": "motivates", "specializes": "specializes", "variant_of": "is a variant of",
    "implements": "implements", "complements": "complements", "conflicts_with": "conflicts with",
    "alternative_to": "is an alternative to", "requires": "requires", "depends_on": "depends on",
    "addresses": "is designed to address", "validated_by": "is validated by", "measures": "measures",
    "conforms_to": "conforms to", "compared_with": "is compared with",
    "applicable_when": "is applicable when", "contraindicated_when": "is contraindicated when",
}


@dataclass
class KnowledgeView:
    """What a given layer may see: all proposals ('proposed') or only human-approved records ('approved')."""

    layer: str
    cards: dict[str, dict]
    assertion_ids: set[str]
    sources: dict[str, dict]
    conditions: dict[str, str]

    @classmethod
    def load(cls, layer: str = "proposed", result: CompileResult | None = None, ws=SEED) -> "KnowledgeView":
        import yaml
        result = result or compile_workspace(ws)
        graph = result.proposed if layer == "proposed" else result.approved
        ids = {str(o) for o in graph.objects(None, MKG.id)}
        cards = {i: c for i, c in result.entities.items() if i in ids}
        assertions = {a["id"] for c in cards.values() for a in c.get("assertions") or [] if a["id"] in ids}
        srcs = (yaml.safe_load(ws.sources_file.read_text(encoding="utf-8")) or {}).get("sources", [])
        conds = (yaml.safe_load(ws.conditions_file.read_text(encoding="utf-8")) or {}).get("conditions", [])
        return cls(layer, cards, assertions, {s["id"]: s for s in srcs}, {c["id"]: c["label"] for c in conds})

    def label(self, entity_id: str) -> str:
        return (self.cards.get(entity_id) or {}).get("label", entity_id)


def entity_text(card: dict) -> str:
    parts = [card.get("label", ""), card.get("type", "")]
    parts += [str(card[f]) for f in DOC_FIELDS if card.get(f)]
    for f in LIST_FIELDS:
        parts += [str(v) for v in card.get(f) or []]
    return "\n".join(parts)


def _encoder():
    if os.getenv("AIMKG_ENCODER") == "minilm":
        from ..retrieval.dense import SentenceTransformerEncoder
        return SentenceTransformerEncoder("sentence-transformers/all-MiniLM-L6-v2")
    return HashingEncoder(512)


class EntityIndex:
    def __init__(self, view: KnowledgeView, encoder=None):
        self.view = view
        self.ids = sorted(view.cards)
        texts = [entity_text(view.cards[i]) for i in self.ids]
        self.bm25 = BM25().fit(texts)
        self.dense = DenseIndex(encoder or _encoder()).fit(texts) if texts else None

    def search(self, query: str, mode: str = "hybrid", k: int = 5) -> list[tuple[str, float]]:
        if not self.ids:
            return []
        depth = max(k, 20)
        lex = self.bm25.search(query, depth)
        if mode == "lexical":
            return [(self.ids[i], s) for i, s in lex[:k]]
        vec = self.dense.search(query, depth)
        if mode == "vector":
            return [(self.ids[i], s) for i, s in vec[:k]]
        fused = reciprocal_rank_fusion([[i for i, _ in lex], [i for i, _ in vec]], k=60, top_n=k)
        return [(self.ids[i], s) for i, s in fused]

    def vocabulary_coverage(self, query: str) -> float:
        content = [t for t in tokenize(query) if t not in STOPWORDS]
        return sum(t in self.bm25.idf for t in content) / len(content) if content else 0.0

    def lexical_signal(self, query: str) -> float:
        """Best BM25 score of the query's content words (stopwords removed): a cheap 'is this about anything
        in the graph?' signal used for abstention."""
        content = " ".join(t for t in tokenize(query) if t not in STOPWORDS)
        hits = self.bm25.search(content, 1) if content else []
        return hits[0][1] if hits else 0.0


def link_entities(query: str, view: KnowledgeView, index: EntityIndex | None = None, k: int = 3) -> list[dict]:
    """Exact label/alias mentions first (longest match wins), then retrieval candidates as low-confidence links."""
    q = f" {' '.join(tokenize(query))} "
    names = []
    for eid, card in view.cards.items():
        for name in [card.get("label", ""), *(card.get("aliases") or []), eid.replace("-", " ")]:
            toks = " ".join(tokenize(name))
            if toks:
                names.append((len(toks), toks, eid))
    linked, covered = [], []
    for _, toks, eid in sorted(names, reverse=True):
        pos = q.find(f" {toks} ")
        if pos < 0 or any(a <= pos < b for a, b in covered) or eid in {x["id"] for x in linked}:
            continue
        covered.append((pos, pos + len(toks) + 1))
        linked.append({"id": eid, "method": "label", "confidence": 1.0, "position": pos})
    linked.sort(key=lambda x: x["position"])
    if not linked and index is not None:
        for eid, score in index.search(query, "hybrid", k)[:1]:
            linked.append({"id": eid, "method": "retrieval", "confidence": round(score, 4), "position": -1})
    return linked


@dataclass
class ContextItem:
    cid: str
    kind: str
    entities: list[str]
    text: str
    status: str
    refs: list[str] = field(default_factory=list)

    def render(self) -> str:
        return f"[{self.cid}] ({self.kind}, {self.status}) {self.text}"


def _entity_item(view: KnowledgeView, eid: str) -> tuple[str, list[str], str]:
    c = view.cards[eid]
    bits = [f"{c['label']} ({c['type']}): {c.get('definition', '').strip()}"]
    for key, title in (("statement", "Statement"), ("problem", "Problem"), ("solution", "Solution")):
        if c.get(key):
            bits.append(f"{title}: {c[key]}")
    for key, title in (("forces", "Forces"), ("tradeoffs", "Trade-offs"), ("when_not_to_use", "Not when"),
                       ("misconceptions", "Misconceptions")):
        if c.get(key):
            bits.append(f"{title}: " + "; ".join(map(str, c[key])))
    return " ".join(bits), list(c.get("sources") or []), (c.get("review") or {}).get("status", "proposed")


def _assertion_text(view: KnowledgeView, subject: str, a: dict) -> tuple[str, list[str]]:
    verb = {"mayImprove": "may improve", "mayDegrade": "may degrade", "mayCause": "may cause"}[a["predicate"]]
    text = f"Claim: {view.label(subject)} {verb} {view.label(a['object'])}"
    if a.get("metric"):
        text += f" (measured by {view.label(a['metric'])})"
    if a.get("conditions"):
        text += " when " + " and ".join(view.conditions.get(c, c) for c in a["conditions"])
    srcs = [e["source"] for e in a.get("evidence") or []]
    states = [f"{s} ({view.sources.get(s, {}).get('status', 'unknown')})" for s in srcs]
    text += ". Evidence: " + (", ".join(states) if states else "none recorded") + "."
    return text, srcs


def assemble_context(view: KnowledgeView, seeds: list[str], hops: int = 1, budget_tokens: int = 1800,
                     include_neighbors: bool = True) -> list[ContextItem]:
    """Seed entities, then their claims, distinctions and typed relations, then neighbours, within a token budget."""
    items: list[ContextItem] = []
    used = 0
    seen_entities: set[str] = set()

    def add(kind, entities, text, status, refs=()):
        nonlocal used
        cost = max(1, len(text) // 4)
        if used + cost > budget_tokens:
            return False
        items.append(ContextItem(f"E{len(items) + 1}", kind, list(entities), text, status, list(refs)))
        used += cost
        return True

    frontier = [s for s in seeds if s in view.cards]
    for depth in range(hops + 1):
        nxt = []
        for eid in frontier:
            if eid in seen_entities:
                continue
            seen_entities.add(eid)
            text, refs, status = _entity_item(view, eid)
            if not add("entity", [eid], text, status, refs):
                return items
            if depth == hops and depth > 0:
                continue
            card = view.cards[eid]
            for a in card.get("assertions") or []:
                if a["id"] in view.assertion_ids:
                    t, refs = _assertion_text(view, eid, a)
                    add("claim", [eid, a["object"]], t, (a.get("review") or {}).get("status", "proposed"), refs)
            for d in card.get("distinguished_from") or []:
                if d["entity"] in view.cards:
                    add("distinction", [eid, d["entity"]],
                        f"{card['label']} vs {view.label(d['entity'])}: {d['criterion']}", "proposed")
            for rel, targets in (card.get("relations") or {}).items():
                for t in targets if isinstance(targets, list) else [targets]:
                    obj = view.conditions.get(t) if rel in ("applicable_when", "contraindicated_when") else (
                        view.label(t) if t in view.cards else None)
                    if obj:
                        add("relation", [eid] + ([t] if t in view.cards else []),
                            f"{card['label']} {RELATION_WORDS.get(rel, rel)} {obj}.", "structural")
                        if t in view.cards and include_neighbors:
                            nxt.append(t)
            for pre in card.get("prerequisites") or []:
                if pre in view.cards:
                    add("relation", [pre, eid], f"Understand {view.label(pre)} before {card['label']}.", "structural")
            for other_id, other in view.cards.items():
                for rel, targets in (other.get("relations") or {}).items():
                    if eid in (targets if isinstance(targets, list) else [targets]) and include_neighbors:
                        add("relation", [other_id, eid],
                            f"{other['label']} {RELATION_WORDS.get(rel, rel)} {card['label']}.", "structural")
                        nxt.append(other_id)
        frontier = nxt
    return items


def citations_in(text: str) -> list[str]:
    return sorted(set(re.findall(r"\[(E\d+)\]", text)), key=lambda x: int(x[1:]))


__all__ = ["ContextItem", "EntityIndex", "KnowledgeView", "assemble_context", "citations_in", "entity_text",
           "link_entities", "normalize"]
