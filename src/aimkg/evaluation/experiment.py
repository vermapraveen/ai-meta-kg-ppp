"""Pre-registered retrieval experiment runner.

A real run refuses to start unless the learner's prediction file is complete, attributed to a human, tracked by git
and committed (unchanged since its last commit). Smoke runs use a synthetic corpus and model-free components;
their numbers are meaningless and are never treated as evidence.
"""

import json
import platform
import subprocess
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np
import yaml

from ..paths import EXPERIMENTS_DIR, REPORTS_DIR, ROOT
from ..retrieval.bm25 import BM25
from ..retrieval.dense import DenseIndex, HashingEncoder
from ..retrieval.fusion import reciprocal_rank_fusion
from ..retrieval.rerank import OverlapReranker, rerank
from . import datasets
from .metrics import mean, percentile, recall_at_k

CONFIGS = EXPERIMENTS_DIR / "configs"
PREDICTIONS = EXPERIMENTS_DIR / "predictions"
RESULTS = EXPERIMENTS_DIR / "results"
PREDICTION_FIELDS = ("direction", "min", "max")
AGENT_NAMES = {"agent", None, ""}


class PreregistrationError(RuntimeError):
    pass


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False).stdout.strip()


def load_config(exp_id: str) -> dict:
    return yaml.safe_load((CONFIGS / f"{exp_id}.yaml").read_text(encoding="utf-8"))


def check_preregistration(exp_id: str, config: dict) -> dict:
    """Return provenance of the committed prediction, or raise PreregistrationError explaining what is missing."""
    path = PREDICTIONS / f"{exp_id}.yaml"
    if not path.exists():
        raise PreregistrationError(f"no prediction file {path}")
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    problems = []
    if doc.get("predicted_by") in AGENT_NAMES:
        problems.append("predicted_by must name the human learner")
    if not doc.get("predicted_on"):
        problems.append("predicted_on is empty")
    preds = doc.get("predictions") or {}
    for h in config["hypotheses"]:
        p = preds.get(h["id"]) or {}
        missing = [f for f in PREDICTION_FIELDS if p.get(f) is None]
        if missing:
            problems.append(f"{h['id']}: missing {', '.join(missing)}")
        elif p["direction"] not in (">", "<", "="):
            problems.append(f"{h['id']}: direction must be '>', '<' or '='")
    rel = path.relative_to(ROOT).as_posix()
    if not _git("ls-files", rel):
        problems.append(f"{rel} is not committed to git")
    elif _git("status", "--porcelain", "--", rel, f"experiments/configs/{exp_id}.yaml"):
        problems.append(f"{rel} or the config has uncommitted changes; commit predictions before running")
    if problems:
        raise PreregistrationError("pre-registration incomplete:\n  - " + "\n  - ".join(problems))
    commit = _git("log", "-1", "--format=%H %cI", "--", rel).split()
    return {"file": rel, "commit": commit[0], "committed_at": commit[1], "predicted_by": doc["predicted_by"],
            "predicted_on": str(doc["predicted_on"]), "predictions": preds}


def _versions() -> dict:
    out = {}
    for pkg in ("numpy", "rdflib", "torch", "transformers", "sentence-transformers", "huggingface-hub"):
        try:
            out[pkg] = version(pkg)
        except PackageNotFoundError:
            out[pkg] = None
    return out


def _resolve_revision(model: str, revision: str | None) -> str | None:
    if revision:
        return revision
    from huggingface_hub import HfApi
    return HfApi().model_info(model).sha


@dataclass
class MethodRun:
    rankings: dict[str, list[str]] = field(default_factory=dict)
    latencies_ms: dict[str, float] = field(default_factory=dict)


def _build(config: dict, corpus: datasets.Corpus, smoke: bool):
    m = config["methods"]
    timings = {}
    t = time.perf_counter()
    bm25 = BM25(**m["bm25"]).fit(corpus.texts)
    timings["bm25_index_s"] = time.perf_counter() - t
    models = {}
    if smoke:
        encoder, reranker = HashingEncoder(), OverlapReranker()
    else:
        from ..retrieval.dense import SentenceTransformerEncoder
        from ..retrieval.rerank import CrossEncoderReranker
        dense_rev = _resolve_revision(m["dense"]["model"], m["dense"].get("revision"))
        rerank_rev = _resolve_revision(m["hybrid-rerank"]["model"], m["hybrid-rerank"].get("revision"))
        encoder = SentenceTransformerEncoder(m["dense"]["model"], dense_rev, m["dense"].get("batch_size", 64))
        reranker = CrossEncoderReranker(m["hybrid-rerank"]["model"], rerank_rev, m["hybrid-rerank"].get("max_length", 512))
        models = {"dense": {"model": encoder.name, "revision": dense_rev},
                  "reranker": {"model": reranker.name, "revision": rerank_rev}}
    t = time.perf_counter()
    dense = DenseIndex(encoder).fit(corpus.texts)
    timings["dense_index_s"] = time.perf_counter() - t
    depth, rrf_k, top_n = m["hybrid"]["depth"], m["hybrid"]["rrf_k"], config["metrics"]["retrieve_top"]
    ids = corpus.doc_ids

    def run_bm25(q):
        return [ids[i] for i, _ in bm25.search(q, top_n)]

    def run_dense(q):
        return [ids[i] for i, _ in dense.search(q, top_n)]

    def hybrid_idx(q):
        lists = [[i for i, _ in bm25.search(q, depth)], [i for i, _ in dense.search(q, depth)]]
        return [i for i, _ in reciprocal_rank_fusion(lists, k=rrf_k, top_n=max(depth, top_n))]

    def run_hybrid(q):
        return [ids[i] for i in hybrid_idx(q)[:top_n]]

    def run_rerank(q):
        candidates = hybrid_idx(q)
        head = [i for i, _ in rerank(reranker, q, candidates[: m["hybrid-rerank"]["depth"]], corpus.texts,
                                     m["hybrid-rerank"]["depth"])]
        return [ids[i] for i in (head + candidates[len(head):])[:top_n]]

    methods = {"bm25": run_bm25, "dense": run_dense, "hybrid": run_hybrid, "hybrid-rerank": run_rerank}
    return methods, timings, models, {"encoder": encoder.name, "reranker": reranker.name}


def _bootstrap(a: list[float], b: list[float], stat, comparison: str, n: int, seed: int) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    a_arr, b_arr, size = np.asarray(a), np.asarray(b), len(a)
    samples = []
    for _ in range(n):
        idx = rng.integers(0, size, size)
        sa, sb = stat(a_arr[idx]), stat(b_arr[idx])
        samples.append(sa - sb if comparison == "difference" else sa / sb)
    lo, hi = np.percentile(samples, [2.5, 97.5])
    return float(lo), float(hi)


def _per_query(metric: str, run: MethodRun, corpus: datasets.Corpus, qids: list[str]) -> list[float]:
    if metric.startswith("recall@"):
        k = int(metric.split("@")[1])
        return [recall_at_k(run.rankings[q], corpus.qrels[q], k) for q in qids]
    return [run.latencies_ms[q] for q in qids]


def _statistic(metric: str):
    if metric.startswith("recall@"):
        return lambda v: float(np.mean(v))
    q = float(metric.removeprefix("p").removesuffix("_ms"))
    return lambda v: float(np.percentile(v, q, method="linear"))


def evaluate_hypotheses(config, runs, corpus, qids, preregistration, seed):
    outcomes = []
    for h in config["hypotheses"]:
        a, b = h["compare"]
        va, vb = (_per_query(h["metric"], runs[x], corpus, qids) for x in (a, b))
        stat = _statistic(h["metric"])
        sa, sb = stat(va), stat(vb)
        actual = sa - sb if h["comparison"] == "difference" else sa / sb
        ci = _bootstrap(va, vb, stat, h["comparison"], config["metrics"].get("bootstrap", 1000), seed)
        neutral = 0.0 if h["comparison"] == "difference" else 1.0
        observed_dir = ">" if actual > neutral else "<" if actual < neutral else "="
        out = {"id": h["id"], "statement": h["statement"], "metric": h["metric"], "compare": h["compare"],
               "comparison": h["comparison"], "value_a": sa, "value_b": sb, "actual": actual, "ci95": ci,
               "observed_direction": observed_dir, "ci_excludes_neutral": not (ci[0] <= neutral <= ci[1])}
        p = (preregistration or {}).get("predictions", {}).get(h["id"])
        if p:
            out["prediction"] = p
            out["direction_correct"] = p["direction"] == observed_dir
            out["within_predicted_range"] = float(p["min"]) <= actual <= float(p["max"])
        outcomes.append(out)
    return outcomes


def run_experiment(exp_id: str, smoke: bool = False, out_dir: Path | None = None) -> Path:
    config = load_config(exp_id)
    preregistration = None if smoke else check_preregistration(exp_id, config)
    ds = config["dataset"]
    corpus = datasets.load("smoke", "smoke") if smoke else datasets.load(ds["source"], ds["name"], ds.get("split", "test"))
    seed = config.get("seed", 0)
    np.random.seed(seed)
    methods, timings, models, components = _build(config, corpus, smoke)
    qids = list(corpus.queries)
    warmup = config["metrics"].get("warmup_queries", 0)
    for q in qids[:warmup]:
        for fn in methods.values():
            fn(corpus.queries[q])
    runs = {name: MethodRun() for name in methods}
    for q in qids:
        text = corpus.queries[q]
        for name, fn in methods.items():
            t = time.perf_counter()
            runs[name].rankings[q] = fn(text)
            runs[name].latencies_ms[q] = (time.perf_counter() - t) * 1000
    summary = {}
    for name, run in runs.items():
        lat = [run.latencies_ms[q] for q in qids]
        summary[name] = {f"recall@{k}": mean(_per_query(f"recall@{k}", run, corpus, qids))
                         for k in config["metrics"]["recall_k"]}
        summary[name] |= {f"p{p}_ms": percentile(lat, p) for p in config["metrics"]["latency_percentiles"]}
        summary[name]["mean_ms"] = float(np.mean(lat))
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    result = {
        "experiment": exp_id, "smoke": smoke, "run_at": stamp,
        "warning": "SMOKE RUN on a synthetic corpus with model-free components; numbers are meaningless." if smoke else None,
        "code_commit": _git("rev-parse", "HEAD"), "code_dirty": bool(_git("status", "--porcelain", "--", "src")),
        "preregistration": preregistration, "config": config,
        "dataset": {"name": corpus.name, "sha256": corpus.sha256, "documents": len(corpus.doc_ids), "queries": len(qids)},
        "components": components, "models": models, "index_timings_s": timings,
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "processor": platform.processor(), "packages": _versions(),
                        "latency_measurement": "sequential single-process wall clock per query, warm-up excluded",
                        "percentile_method": "numpy linear"},
        "summary": summary,
        "hypotheses": evaluate_hypotheses(config, runs, corpus, qids, preregistration, seed),
        "per_query": {name: {"latency_ms": run.latencies_ms,
                             "recall@10": dict(zip(qids, _per_query("recall@10", run, corpus, qids), strict=True))}
                      for name, run in runs.items()},
        "lesson": None,
    }
    out_dir = out_dir or RESULTS / exp_id
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / ("smoke.json" if smoke else f"{stamp}.json")
    path.write_text(json.dumps(result, indent=2, sort_keys=False), encoding="utf-8", newline="\n")
    if not smoke:
        write_report(result, REPORTS_DIR / f"{exp_id}-{stamp}.md")
    return path


def _fmt(v, digits=3):
    return "null" if v is None else f"{v:.{digits}f}"


def write_report(result: dict, path: Path) -> None:
    lines = [f"# {result['config']['title']} — run {result['run_at']}", "",
             (f"Dataset: {result['dataset']['name']} ({result['dataset']['documents']} docs, "
              f"{result['dataset']['queries']} queries), sha256 `{result['dataset']['sha256']}`  "),
             (f"Code commit: `{result['code_commit']}`; predictions committed `{result['preregistration']['commit']}` "
              f"at {result['preregistration']['committed_at']} by {result['preregistration']['predicted_by']}"), "",
             "| method | " + " | ".join(next(iter(result["summary"].values())).keys()) + " |",
             "|---" * (1 + len(next(iter(result["summary"].values())))) + "|"]
    for name, s in result["summary"].items():
        lines.append(f"| {name} | " + " | ".join(_fmt(v, 1 if k.endswith("_ms") else 3) for k, v in s.items()) + " |")
    lines += ["", "## Predictions vs outcomes", "",
              "| H | comparison | predicted | actual | 95% CI | direction ok | in range |", "|---|---|---|---|---|---|---|"]
    for h in result["hypotheses"]:
        p = h.get("prediction", {})
        lines.append(f"| {h['id']} | {h['metric']} {h['compare'][0]} vs {h['compare'][1]} ({h['comparison']}) | "
                     f"{p.get('direction')} [{p.get('min')}, {p.get('max')}] | {_fmt(h['actual'])} | "
                     f"[{_fmt(h['ci95'][0])}, {_fmt(h['ci95'][1])}] | {h.get('direction_correct')} | "
                     f"{h.get('within_predicted_range')} |")
    lines += ["", "## Lesson (learner)", "", "_What did you predict, what happened, and what changed in your understanding?_", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
