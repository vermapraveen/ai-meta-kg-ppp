"""Phase 7 gates: machine-readable results, nulls for missing measurements, pre-registration, domain coverage."""

import json

import pytest

from aimkg.evaluation.experiment import PreregistrationError, check_preregistration, load_config
from aimkg.lab import oracles
from aimkg.lab.runner import registry, run_architecture_comparison, run_lab
from aimkg.lab.suites import SUITES


def test_registry_matches_implemented_suites():
    assert {s["id"] for s in registry()} == set(SUITES)
    types = {s["type"] for s in registry()}
    assert {"metamorphic", "differential", "statistical", "adversarial", "contract", "ablation", "performance",
            "regression"} <= types


def test_lab_smoke_is_machine_readable_and_keeps_nulls(tmp_path):
    doc = run_lab(["regression-cq", "judge-calibration", "reasoner-entailment"], "mock", out_dir=tmp_path, write=False)
    json.dumps(doc, default=str)
    by_id = {s["id"]: s for s in doc["suites"]}
    assert by_id["regression-cq"]["status"] == "pass" and by_id["reasoner-entailment"]["status"] == "pass"
    assert by_id["judge-calibration"]["status"] == "pending" and by_id["judge-calibration"]["metrics"]["agreement"] is None
    assert doc["environment"]["llm"] == "mock" and doc["smoke"]


def test_each_seed_domain_has_a_suite_where_feasible():
    doc = run_lab(["regression-cq", "shacl-gate", "contract-answers", "adversarial", "retrieval-recall", "performance",
                   "statistical-determinism", "ablation-context", "metamorphic-irrelevant-entity"], "mock", write=False)
    assert len(doc["coverage"]["covered"]) >= 10


def test_uncalibrated_judge_never_decides():
    from aimkg.llm import MockLLM
    verdict, detail = oracles.llm_judge(MockLLM(default="SUPPORTED"), "x [E1]", "[E1] x",
                                        calibration={"calibrated": False})
    assert verdict is None and "uncalibrated" in detail


@pytest.mark.parametrize(("fn", "args", "expected"), [
    (oracles.exact, (1, 1), True), (oracles.rule, ("abc", r"b"), True), (oracles.human, ("c1",), None),
])
def test_oracles(fn, args, expected):
    assert fn(*args)[0] is expected


def test_architecture_comparison_smoke_and_preregistration():
    with pytest.raises(PreregistrationError):
        check_preregistration("architecture-comparison", load_config("architecture-comparison"))
    result = json.loads(run_architecture_comparison(smoke=True).read_text(encoding="utf-8"))
    assert set(result["summary"]) == {"llm-only", "rag", "graphrag", "ontology-retrieval", "ontology-reasoning"}
    assert {h["id"] for h in result["hypotheses"]} == {f"A{i}" for i in range(1, 7)}
    assert result["smoke"] and "meaningless" in result["warning"] and result["lesson"] is None
