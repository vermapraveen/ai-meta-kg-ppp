"""Test oracles (spec Phase 7). Each returns (verdict, detail) where verdict is True, False or None (= no verdict:
pending human review, or an uncalibrated auxiliary judge whose score must not decide pass/fail)."""

import re
from collections.abc import Callable
from pathlib import Path

import numpy as np
import yaml

from ..paths import EXPERIMENTS_DIR
from ..retrieval.dense import HashingEncoder

CALIBRATION = EXPERIMENTS_DIR / "fixtures" / "judge-calibration.yaml"
MIN_JUDGE_AGREEMENT = 0.8
MIN_JUDGE_LABELS = 10


def exact(actual, expected) -> tuple[bool, str]:
    return actual == expected, f"expected {expected!r}, got {actual!r}"


def semantic(actual: str, expected: str, threshold: float = 0.8, encoder=None) -> tuple[bool, str]:
    """Cosine similarity of embeddings >= threshold. Default encoder is lexical-ish (hashing); pass MiniLM for meaning."""
    enc = encoder or HashingEncoder(512)
    a, b = enc.encode([actual, expected])
    sim = float(np.dot(a, b))
    return sim >= threshold, f"cosine={sim:.3f} (threshold {threshold}, encoder {enc.name})"


def rule(value, predicate: Callable | str, description: str = "") -> tuple[bool, str]:
    ok = bool(re.search(predicate, str(value))) if isinstance(predicate, str) else bool(predicate(value))
    return ok, description or (predicate if isinstance(predicate, str) else predicate.__name__)


def reasoner(closure, triple, expected: str) -> tuple[bool, str]:
    from ..access import ask
    got, why = ask(closure, *triple)
    return got == expected, f"{got} ({why})"


def execution(graph, template: str, params: dict, expected_ids: set[str]) -> tuple[bool, str]:
    from ..access import run_template
    ids = {r.get("id") for r in run_template(graph, template, **params)}
    return expected_ids <= ids, f"expected {sorted(expected_ids)} within {sorted(i for i in ids if i)}"


def human(case_id: str) -> tuple[None, str]:
    return None, f"pending human review ({case_id})"


def judge_calibration(path: Path = CALIBRATION) -> dict:
    """Agreement of the auxiliary LLM judge with human labels; the judge is only 'calibrated' above the threshold."""
    doc = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
    items = [i for i in doc.get("items", []) if i.get("human") is not None and i.get("judge") is not None]
    agreement = float(np.mean([i["human"] == i["judge"] for i in items])) if items else None
    calibrated = agreement is not None and len(items) >= MIN_JUDGE_LABELS and agreement >= MIN_JUDGE_AGREEMENT
    return {"labels": len(items), "agreement": agreement, "calibrated": calibrated,
            "threshold": MIN_JUDGE_AGREEMENT, "min_labels": MIN_JUDGE_LABELS}


JUDGE_PROMPT = """You grade whether an ANSWER is fully supported by the CONTEXT items it cites.
Reply with exactly one word: SUPPORTED or UNSUPPORTED."""


def llm_judge(llm, answer: str, context: str, calibration: dict | None = None) -> tuple[bool | None, str]:
    """Auxiliary evaluator. Returns the judge's verdict only when calibrated; otherwise None plus the raw verdict."""
    calibration = calibration or judge_calibration()
    r = llm.chat([{"role": "system", "content": JUDGE_PROMPT},
                  {"role": "user", "content": f"CONTEXT:\n{context}\n\nANSWER:\n{answer}"}], name="judge")
    verdict = r.text.strip().upper().startswith("SUPPORTED")
    if not calibration["calibrated"]:
        return None, f"uncalibrated judge said {'SUPPORTED' if verdict else 'UNSUPPORTED'} (not used for pass/fail)"
    return verdict, f"calibrated judge (agreement {calibration['agreement']:.2f})"
