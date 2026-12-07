"""Lab runner and the pre-registered architecture comparison (spec Phase 7)."""

import json
import platform
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import yaml

from ..evaluation.experiment import (
    PREDICTIONS,
    PreregistrationError,
    _git,
    _versions,
    check_preregistration,
    load_config,
)
from ..paths import EXPERIMENTS_DIR, REPORTS_DIR
from .suites import SUITES, LabContext, SuiteResult

REGISTRY = EXPERIMENTS_DIR / "registry.yaml"
LAB_RESULTS = EXPERIMENTS_DIR / "results" / "lab"


def registry() -> list[dict]:
    return yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))["suites"]


def _llm(kind: str):
    if kind == "mock":
        from ..discovery.mock import mock_discovery_llm
        return mock_discovery_llm()
    from ..llm import get_llm
    return get_llm(kind)


def _environment(ctx: LabContext) -> dict:
    return {"python": platform.python_version(), "platform": platform.platform(), "processor": platform.processor(),
            "packages": _versions(), "llm": ctx.llm_kind, "model": getattr(ctx.llm, "model", None),
            "seed": ctx.seed, "repetitions": ctx.repetitions, "code_commit": _git("rev-parse", "HEAD"),
            "code_dirty": bool(_git("status", "--porcelain", "--", "src"))}


def domain_coverage(results: list[SuiteResult]) -> dict:
    from ..compile import compile_workspace
    from ..paths import SEED
    seed_domains = sorted({d for c in compile_workspace(SEED).entities.values() for d in c.get("domains") or []})
    reg = {s["id"]: s for s in registry()}
    ran = {r.id for r in results if r.status in ("pass", "fail")}
    covered = {d for sid in ran for d in reg.get(sid, {}).get("domains", [])}
    return {"seed_domains": seed_domains, "covered": sorted(covered & set(seed_domains)),
            "uncovered": sorted(set(seed_domains) - covered)}


def run_lab(suite_ids: list[str] | None = None, llm_kind: str = "mock", repetitions: int = 3,
            out_dir: Path = LAB_RESULTS, write: bool = True) -> dict:
    ctx = LabContext(_llm(llm_kind), llm_kind, repetitions=repetitions)
    results = []
    for sid in suite_ids or list(SUITES):
        try:
            results.append(SUITES[sid](ctx))
        except Exception as exc:  # noqa: BLE001 - a failing suite must not hide the others
            results.append(SuiteResult(sid, "error", "fail", {}, [], f"{type(exc).__name__}: {exc}"))
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    doc = {"run_at": stamp, "smoke": llm_kind == "mock",
           "warning": "Mock LLM: LLM-dependent measurements exercise the harness only." if llm_kind == "mock" else None,
           "environment": _environment(ctx), "suites": [asdict(r) for r in results],
           "coverage": domain_coverage(results)}
    if write:
        out_dir.mkdir(parents=True, exist_ok=True)
        name = "smoke-latest" if llm_kind == "mock" else stamp
        (out_dir / f"{name}.json").write_text(json.dumps(doc, indent=1, default=str), encoding="utf-8", newline="\n")
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        (REPORTS_DIR / f"lab-{name}.md").write_text(render_lab_report(doc), encoding="utf-8", newline="\n")
    return doc


def _fmt(v):
    if v is None:
        return "null"
    if isinstance(v, float):
        return f"{v:.3f}"
    if isinstance(v, dict):
        return ", ".join(f"{k}={_fmt(x)}" for k, x in v.items())
    if isinstance(v, list):
        return "[" + ", ".join(_fmt(x) for x in v) + "]"
    return str(v)


def render_lab_report(doc: dict) -> str:
    lines = [f"# Lab run {doc['run_at']}", ""]
    if doc["warning"]:
        lines += [f"> {doc['warning']}", ""]
    env = doc["environment"]
    lines += [(f"LLM `{env['llm']}` / model `{env['model']}`, seed {env['seed']}, repetitions {env['repetitions']}, "
              f"commit `{env['code_commit'][:10]}`{' (dirty)' if env['code_dirty'] else ''}."), "",
              "| suite | type | status | metrics |", "|---|---|---|---|"]
    for s in doc["suites"]:
        lines.append(f"| {s['id']} | {s['type']} | {s['status']} | {_fmt(s['metrics'])} |")
    cov = doc["coverage"]
    lines += ["", (f"Seed domains with a runnable suite: {len(cov['covered'])}/{len(cov['seed_domains'])}. "
              f"Uncovered: {', '.join(cov['uncovered']) or 'none'}."), ""]
    for s in doc["suites"]:
        failing = [c for c in s["cases"] if c["verdict"] is False]
        if failing:
            lines += [f"## {s['id']} failures", ""] + [f"- {c['case']}: {c['detail']}" for c in failing[:20]] + [""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------- architecture comparison

ARMS = {
    "llm-only": ("proposed", "llm-only", False),
    "rag": ("proposed", "retrieval", False),
    "graphrag": ("proposed", "graph", False),
    "ontology-retrieval": ("proposed", "sparql", False),
    "ontology-reasoning": ("proposed", "sparql", True),
}


def _per_question(results, metric: str) -> list[float]:
    if metric == "entity_recall":
        return [r.entity_recall for r in results if r.entity_recall is not None]
    if metric == "abstention_accuracy":
        return [float(r.correct_abstention) for r in results if r.correct_abstention is not None]
    if metric == "p95_ms":
        return [r.latency_ms for r in results]
    if metric == "tokens":
        return [float(r.tokens) for r in results]
    raise KeyError(metric)


def _stat(metric: str, values: np.ndarray) -> float:
    return float(np.percentile(values, 95)) if metric == "p95_ms" else float(np.mean(values))


def run_architecture_comparison(exp_id: str = "architecture-comparison", smoke: bool = False) -> Path:
    from ..access import layer_graph
    from ..discovery.compare import load_golden, run_comparison, summarize
    from ..discovery.engine import Discovery
    from ..discovery.index import KnowledgeView
    config = load_config(exp_id)
    prereg = None if smoke else check_preregistration(exp_id, config)
    llm_kind = "mock" if smoke else config.get("llm", "remote")
    llm = _llm(llm_kind)
    golden = load_golden()
    reps = config.get("repetitions", 1)
    per_arm = {}
    for arm in config["arms"]:
        layer, mode, inferred = ARMS[arm]
        view = KnowledgeView.load(layer)
        d = Discovery(view, llm, graph=layer_graph(layer, inferred=inferred) if inferred else None)
        per_arm[arm] = run_comparison(d, [mode], golden, repetitions=reps)
    summary = {arm: summarize(rs)[ARMS[arm][1]] for arm, rs in per_arm.items()}
    rng = np.random.default_rng(config.get("seed", 13))
    outcomes = []
    for h in config["hypotheses"]:
        a, b = h["compare"]
        va = np.asarray(_per_question(per_arm[a], h["metric"]))
        vb = np.asarray(_per_question(per_arm[b], h["metric"]))
        if len(va) == 0 or len(vb) == 0:
            outcomes.append({"id": h["id"], "actual": None, "note": "metric not measurable for an arm"})
            continue
        sa, sb = _stat(h["metric"], va), _stat(h["metric"], vb)
        actual = sa - sb if h["comparison"] == "difference" else (sa / sb if sb else None)
        boots = []
        for _ in range(config.get("bootstrap", 1000)):
            ia, ib = rng.integers(0, len(va), len(va)), rng.integers(0, len(vb), len(vb))
            x, y = _stat(h["metric"], va[ia]), _stat(h["metric"], vb[ib])
            boots.append(x - y if h["comparison"] == "difference" else (x / y if y else np.nan))
        ci = [float(v) for v in np.nanpercentile(boots, [2.5, 97.5])]
        out = {"id": h["id"], "statement": h["statement"], "value_a": sa, "value_b": sb, "actual": actual, "ci95": ci}
        p = (prereg or {}).get("predictions", {}).get(h["id"])
        if p and actual is not None:
            neutral = 0.0 if h["comparison"] == "difference" else 1.0
            observed = ">" if actual > neutral else "<" if actual < neutral else "="
            out |= {"prediction": p, "direction_correct": p["direction"] == observed,
                    "within_predicted_range": float(p["min"]) <= actual <= float(p["max"])}
        outcomes.append(out)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    doc = {"experiment": exp_id, "smoke": smoke, "run_at": stamp, "preregistration": prereg, "config": config,
           "warning": "SMOKE RUN with the mock LLM: numbers are meaningless." if smoke else None,
           "environment": _environment(LabContext(llm, llm_kind, repetitions=reps)),
           "golden": {"questions": len(golden["questions"]), "review": golden.get("review")},
           "summary": summary, "hypotheses": outcomes,
           "per_question": {arm: [asdict(r) for r in rs] for arm, rs in per_arm.items()}, "lesson": None}
    out_dir = EXPERIMENTS_DIR / "results" / exp_id
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / ("smoke.json" if smoke else f"{stamp}.json")
    path.write_text(json.dumps(doc, indent=1, default=str), encoding="utf-8", newline="\n")
    return path


__all__ = ["PREDICTIONS", "PreregistrationError", "registry", "render_lab_report", "run_architecture_comparison",
           "run_lab"]
