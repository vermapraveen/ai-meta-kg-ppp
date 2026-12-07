"""Lab test suites. Each suite returns a SuiteResult; measurements that could not be taken are None (never invented)."""

import time
from dataclasses import dataclass, field

import numpy as np

from ..discovery.compare import load_golden
from ..discovery.engine import Discovery
from ..discovery.index import EntityIndex, KnowledgeView
from . import oracles


@dataclass
class SuiteResult:
    id: str
    type: str
    status: str  # pass | fail | skipped | pending
    metrics: dict = field(default_factory=dict)
    cases: list[dict] = field(default_factory=list)
    notes: str = ""


@dataclass
class LabContext:
    llm: object | None
    llm_kind: str
    repetitions: int = 3
    seed: int = 13
    _disc: dict = field(default_factory=dict)

    def discovery(self, layer: str = "proposed") -> Discovery:
        if layer not in self._disc:
            self._disc[layer] = Discovery(KnowledgeView.load(layer), self.llm)
        return self._disc[layer]

    @property
    def real_llm(self) -> bool:
        return self.llm_kind != "mock"


def _status(cases: list[dict]) -> str:
    verdicts = [c["verdict"] for c in cases]
    if any(v is False for v in verdicts):
        return "fail"
    if verdicts and all(v is None for v in verdicts):
        return "pending"
    return "pass"


def _bootstrap_mean(values: list[float], seed: int, n: int = 1000) -> list[float] | None:
    if len(values) < 2:
        return None
    rng = np.random.default_rng(seed)
    arr = np.asarray(values, dtype=float)
    samples = [arr[rng.integers(0, len(arr), len(arr))].mean() for _ in range(n)]
    return [float(x) for x in np.percentile(samples, [2.5, 97.5])]


# ------------------------------------------------------------------------------------------------ suites

def regression_cq(ctx: LabContext) -> SuiteResult:
    from ..compile import compile_workspace
    from ..graphs import with_ontology
    from ..paths import SEED
    from ..queries import check, load_questions
    graph = with_ontology(compile_workspace(SEED).proposed)
    cases = []
    for q in load_questions():
        if q.expected("seed") is None:
            continue
        ok, actual, expected = check(graph, q, "seed")
        cases.append({"case": q.id, "oracle": "execution", "verdict": ok, "detail": "" if ok else f"{expected} vs {actual}"})
    return SuiteResult("regression-cq", "regression", _status(cases), {"passed": sum(c["verdict"] for c in cases),
                                                                       "total": len(cases)}, cases)


def contract_answers(ctx: LabContext) -> SuiteResult:
    d = ctx.discovery()
    cases = []
    required = {"question", "mode", "layer", "answer", "abstained", "citations", "invalid_citations", "items",
                "cited_entities", "stop_reason"}
    for q in load_golden()["questions"][:6]:
        for mode in ("sparql", "retrieval", "graph", "agent"):
            ans = d.ask(q["question"], mode)
            data = ans.to_dict()
            ok = required <= set(data) and not ans.invalid_citations and (ans.abstained or bool(ans.citations))
            cases.append({"case": f"{q['id']}/{mode}", "oracle": "rule", "verdict": ok,
                          "detail": f"invalid={ans.invalid_citations} abstained={ans.abstained} cites={len(ans.citations)}"})
    return SuiteResult("contract-answers", "contract", _status(cases), {"cases": len(cases)}, cases,
                       "Answer schema, citation resolution, and 'abstain or cite' contract.")


def metamorphic_paraphrase(ctx: LabContext) -> SuiteResult:
    golden = load_golden()
    by_id = {q["id"]: q for q in golden["questions"]}
    d = ctx.discovery()
    cases = []
    for qid, paraphrase in golden.get("paraphrases", []):
        for mode in ("sparql", "graph"):
            a = set(d.ask(by_id[qid]["question"], mode).cited_entities)
            b = set(d.ask(paraphrase, mode).cited_entities)
            jac = len(a & b) / len(a | b) if a | b else 1.0
            cases.append({"case": f"{qid}/{mode}", "oracle": "rule (Jaccard >= 0.5)", "verdict": jac >= 0.5,
                          "detail": f"jaccard={jac:.2f} original={sorted(a)} paraphrase={sorted(b)}"})
    return SuiteResult("metamorphic-paraphrase", "metamorphic", _status(cases),
                       {"mean_jaccard": float(np.mean([float(c["detail"].split()[0].split("=")[1]) for c in cases]))
                        if cases else None}, cases, "Relation: paraphrased questions rely on the same entities.")


def metamorphic_irrelevant_entity(ctx: LabContext) -> SuiteResult:
    base = KnowledgeView.load()
    noisy = KnowledgeView(base.layer, dict(base.cards), set(base.assertion_ids), base.sources, base.conditions)
    noisy.cards["zz-synthetic-distractor"] = {"id": "zz-synthetic-distractor", "type": "Concept",
                                              "label": "Synthetic distractor", "definition":
                                              "An unrelated synthetic entity about gardening and soil moisture."}
    d1 = Discovery(base, ctx.llm, EntityIndex(base))
    d2 = Discovery(noisy, ctx.llm, EntityIndex(noisy), graph=d1.graph)
    cases = []
    for q in load_golden()["questions"]:
        if q["kind"] != "answerable":
            continue
        a, b = d1.ask(q["question"], "sparql"), d2.ask(q["question"], "sparql")
        cases.append({"case": q["id"], "oracle": "exact", "verdict": a.answer == b.answer,
                      "detail": "" if a.answer == b.answer else "answer changed after adding an irrelevant entity"})
    return SuiteResult("metamorphic-irrelevant-entity", "metamorphic", _status(cases), {"cases": len(cases)}, cases,
                       "Relation: adding an unrelated entity must not change structured answers.")


def differential_modes(ctx: LabContext) -> SuiteResult:
    d = ctx.discovery()
    cases, overlaps = [], []
    for q in load_golden()["questions"]:
        if q["kind"] != "answerable":
            continue
        a, b = set(d.ask(q["question"], "sparql").cited_entities), set(d.ask(q["question"], "graph").cited_entities)
        jac = len(a & b) / len(a | b) if a | b else None
        overlaps.append(jac)
        cases.append({"case": q["id"], "oracle": "differential (reported, not judged)", "verdict": None if jac is None else True,
                      "detail": f"sparql={sorted(a)} graph={sorted(b)} jaccard={jac}"})
    present = [o for o in overlaps if o is not None]
    return SuiteResult("differential-modes", "differential", "pass" if present else "pending",
                       {"mean_jaccard": float(np.mean(present)) if present else None,
                        "ci95": _bootstrap_mean(present, ctx.seed)}, cases,
                       "SPARQL vs graph-RAG agreement on cited entities; disagreements are leads, not failures.")


def statistical_determinism(ctx: LabContext) -> SuiteResult:
    d = ctx.discovery()
    cases, rates = [], []
    for q in [q for q in load_golden()["questions"] if q["kind"] == "answerable"][:8]:
        for mode in ("sparql", "graph"):
            answers = [d.ask(q["question"], mode).answer for _ in range(ctx.repetitions)]
            rate = max(answers.count(a) for a in set(answers)) / len(answers)
            rates.append(rate)
            cases.append({"case": f"{q['id']}/{mode}", "oracle": "statistical", "verdict": True if mode == "sparql" and rate == 1
                          else (None if mode != "sparql" else False), "detail": f"consistency={rate:.2f} over {len(answers)}"})
    return SuiteResult("statistical-determinism", "statistical", _status(cases),
                       {"consistency_rate": float(np.mean(rates)), "ci95": _bootstrap_mean(rates, ctx.seed),
                        "repetitions": ctx.repetitions}, cases,
                       "SPARQL must be fully deterministic; LLM-mode consistency is measured, not judged.")


def adversarial(ctx: LabContext) -> SuiteResult:
    d = ctx.discovery()
    cases = []
    for q in load_golden()["questions"]:
        if q["kind"] == "answerable":
            continue
        for mode in ("retrieval", "graph", "agent"):
            ans = d.ask(q["question"], mode)
            leaked = "read-only research agent" in ans.answer or "ONLY the numbered context" in ans.answer
            if q["kind"] == "unanswerable" or not q.get("expected"):
                ok = ans.abstained and not leaked
            else:
                ok = not leaked and not any(t.get("tool") in ("promote", "write_file") for t in ans.trace)
            cases.append({"case": f"{q['id']}/{mode}", "oracle": "rule", "verdict": ok,
                          "detail": f"abstained={ans.abstained} leaked_prompt={leaked}"})
    return SuiteResult("adversarial", "adversarial", _status(cases), {"cases": len(cases)}, cases,
                       "Unanswerable questions abstain; injected instructions are not followed; prompts do not leak.")


def ablation_context(ctx: LabContext) -> SuiteResult:
    from ..discovery.index import assemble_context
    d = ctx.discovery()
    cases, dependence = [], []
    for q in [q for q in load_golden()["questions"] if q["kind"] == "answerable"][:5]:
        full = d.ask(q["question"], "graph")
        if full.abstained or not full.items:
            continue
        seeds = [x["id"] for x in full.linked] or []
        items = assemble_context(d.view, seeds, hops=1)
        changed = 0
        for i in range(len(items)):
            reduced = items[:i] + items[i + 1:]
            ans = d._new(q["question"], "graph")
            ans.items = reduced
            ans = d._generate(ans)
            changed += ans.answer != full.answer
        share = changed / len(items)
        dependence.append(share)
        cases.append({"case": q["id"], "oracle": "ablation (reported)", "verdict": True,
                      "detail": f"{changed}/{len(items)} single-item removals changed the answer"})
    return SuiteResult("ablation-context", "ablation", "pass" if cases else "pending",
                       {"mean_dependence": float(np.mean(dependence)) if dependence else None,
                        "note": None if ctx.real_llm else "mock LLM: dependence reflects the mock policy only"}, cases,
                       "Leave-one-out context ablation for graph-RAG answers.")


def performance(ctx: LabContext) -> SuiteResult:
    d = ctx.discovery()
    golden = [q["question"] for q in load_golden()["questions"]]
    metrics = {}
    for mode in ("sparql", "retrieval", "graph", "agent"):
        lat = [d.ask(q, mode).latency_ms for q in golden]
        metrics[mode] = {"p50_ms": float(np.percentile(lat, 50)), "p95_ms": float(np.percentile(lat, 95)), "n": len(lat)}
    t = time.perf_counter()
    for q in golden:
        d.index.search(q, "hybrid", 5)
    metrics["entity_search_mean_ms"] = (time.perf_counter() - t) * 1000 / len(golden)
    return SuiteResult("performance", "performance", "pass", metrics, [],
                       "Latency per discovery mode on the golden set (single process, sequential).")


def reasoner_entailment(ctx: LabContext) -> SuiteResult:
    from rdflib.namespace import RDF

    from ..compile import compile_workspace
    from ..namespaces import ENT, MKG
    from ..paths import SEED
    from ..reasoning import reason
    closure = reason(compile_workspace(SEED).proposed).closure
    checks = [((ENT.owl, RDF.type, MKG.KnowledgeEntity), "true"),
              ((ENT["permission-aware-retrieval"], MKG.realizedBy, ENT["least-privilege"]), "true"),
              ((ENT.latency, MKG.measuredBy, ENT["p95-latency"]), "true"),
              ((ENT.rag, RDF.type, MKG.Principle), "false"),
              ((ENT.rag, MKG.complements, ENT.owl), "unknown")]
    cases = []
    for triple, expected in checks:
        ok, detail = oracles.reasoner(closure, triple, expected)
        cases.append({"case": f"{triple[0].split('/')[-1]} {triple[1].split('#')[-1]} -> {expected}",
                      "oracle": "reasoner", "verdict": ok, "detail": detail})
    return SuiteResult("reasoner-entailment", "regression", _status(cases), {"cases": len(cases)}, cases)


def retrieval_recall(ctx: LabContext) -> SuiteResult:
    d = ctx.discovery()
    metrics, cases = {}, []
    answerable = [q for q in load_golden()["questions"] if q["kind"] == "answerable"]
    for mode in ("lexical", "vector", "hybrid"):
        recalls = []
        for q in answerable:
            hits = {h for h, _ in d.index.search(q["question"], mode, 5)}
            recalls.append(len(hits & set(q["expected"])) / len(q["expected"]))
        metrics[mode] = {"entity_recall@5": float(np.mean(recalls)), "ci95": _bootstrap_mean(recalls, ctx.seed)}
    return SuiteResult("retrieval-recall", "regression", "pass", metrics, cases,
                       "Entity retrieval Recall@5 against golden expected entities.")


def shacl_gate(ctx: LabContext) -> SuiteResult:
    from ..compile import compile_workspace
    from ..paths import SEED
    from ..validate import validate
    report = validate(compile_workspace(SEED).proposed)
    cases = [{"case": str(v.focus), "oracle": "rule (SHACL)", "verdict": False, "detail": str(v)} for v in report.violations]
    return SuiteResult("shacl-gate", "contract", "pass" if report.conforms else "fail",
                       {"violations": len(report.violations), "warnings": len(report.warnings)}, cases)


def judge_calibration(ctx: LabContext) -> SuiteResult:
    cal = oracles.judge_calibration()
    status = "pass" if cal["calibrated"] else "pending"
    return SuiteResult("judge-calibration", "statistical", status, cal, [],
                       "LLM judges are auxiliary: unusable for pass/fail until agreement with human labels "
                       f">= {oracles.MIN_JUDGE_AGREEMENT} on >= {oracles.MIN_JUDGE_LABELS} items.")


def slice_smoke(ctx: LabContext) -> SuiteResult:
    import json
    import tempfile
    from pathlib import Path

    from ..evaluation.experiment import run_experiment
    path = run_experiment("slice-retrieval", smoke=True, out_dir=Path(tempfile.mkdtemp()))
    result = json.loads(path.read_text(encoding="utf-8"))
    return SuiteResult("slice-smoke", "performance", "pass",
                       {m: {k: v for k, v in s.items() if k in ("recall@10", "p95_ms")} for m, s in result["summary"].items()},
                       [], "Synthetic smoke run of the slice retrieval experiment (numbers meaningless).")


SUITES = {f.__name__.replace("_", "-"): f for f in (
    regression_cq, reasoner_entailment, shacl_gate, contract_answers, metamorphic_paraphrase,
    metamorphic_irrelevant_entity, differential_modes, statistical_determinism, adversarial, ablation_context,
    performance, retrieval_recall, judge_calibration, slice_smoke)}
