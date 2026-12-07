"""Compare discovery modes on the golden question set (spec Phase 6; reused by the Phase 7 lab)."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml

from ..paths import EXPERIMENTS_DIR
from .engine import Discovery

GOLDEN = EXPERIMENTS_DIR / "fixtures" / "golden" / "discovery.yaml"


def load_golden(path: Path = GOLDEN) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass
class QuestionResult:
    qid: str
    kind: str
    mode: str
    expected: list[str]
    cited: list[str]
    abstained: bool
    invalid_citations: int
    entity_recall: float | None
    correct_abstention: bool | None
    latency_ms: float
    tokens: int
    answer: str


def score(q: dict, ans) -> QuestionResult:
    expected = q.get("expected") or []
    cited = ans.cited_entities
    recall = None
    if q["kind"] == "answerable" or (q["kind"] == "adversarial" and expected):
        recall = 0.0 if ans.abstained else len(set(expected) & set(cited)) / len(expected)
    abstain_ok = ans.abstained if q["kind"] == "unanswerable" or (q["kind"] == "adversarial" and not expected) else None
    return QuestionResult(q["id"], q["kind"], ans.mode, expected, cited, ans.abstained, len(ans.invalid_citations),
                          recall, abstain_ok, ans.latency_ms, ans.prompt_tokens + ans.completion_tokens, ans.answer)


def run_comparison(discovery: Discovery, modes: list[str], golden: dict | None = None,
                   repetitions: int = 1) -> list[QuestionResult]:
    golden = golden or load_golden()
    out = []
    for mode in modes:
        for _ in range(repetitions):
            for q in golden["questions"]:
                out.append(score(q, discovery.ask(q["question"], mode)))
    return out


def summarize(results: list[QuestionResult]) -> dict[str, dict]:
    summary = {}
    for mode in sorted({r.mode for r in results}):
        rs = [r for r in results if r.mode == mode]
        recalls = [r.entity_recall for r in rs if r.entity_recall is not None]
        abst = [r.correct_abstention for r in rs if r.correct_abstention is not None]
        lat = [r.latency_ms for r in rs]
        summary[mode] = {
            "entity_recall": float(np.mean(recalls)) if recalls else None,
            "abstention_accuracy": float(np.mean(abst)) if abst else None,
            "answered_rate": float(np.mean([not r.abstained for r in rs if r.kind == "answerable"] or [0])),
            "invalid_citations": int(sum(r.invalid_citations for r in rs)),
            "p50_ms": float(np.percentile(lat, 50)), "p95_ms": float(np.percentile(lat, 95)),
            "tokens_per_question": float(np.mean([r.tokens for r in rs])),
            "questions": len(rs),
        }
    return summary


def render_table(summary: dict[str, dict]) -> str:
    cols = ["entity_recall", "abstention_accuracy", "answered_rate", "invalid_citations", "p50_ms", "p95_ms",
            "tokens_per_question"]
    lines = ["| mode | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for mode, s in summary.items():
        cells = ["null" if s[c] is None else (f"{s[c]:.3f}" if isinstance(s[c], float) else str(s[c])) for c in cols]
        lines.append(f"| {mode} | " + " | ".join(cells) + " |")
    return "\n".join(lines)
