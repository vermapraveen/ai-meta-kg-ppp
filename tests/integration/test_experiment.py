import json

import pytest
import yaml

from aimkg.evaluation import experiment
from aimkg.evaluation.experiment import (
    PreregistrationError,
    check_preregistration,
    load_config,
    run_experiment,
)


def test_smoke_run_produces_machine_readable_results(tmp_path):
    path = run_experiment("slice-retrieval", smoke=True, out_dir=tmp_path)
    result = json.loads(path.read_text(encoding="utf-8"))
    assert result["smoke"] and "meaningless" in result["warning"]
    assert set(result["summary"]) == {"bm25", "dense", "hybrid", "hybrid-rerank"}
    assert result["dataset"]["queries"] == 5  # the query without relevant documents is excluded
    assert {h["id"] for h in result["hypotheses"]} == {f"H{i}" for i in range(1, 8)}
    assert result["preregistration"] is None and result["lesson"] is None
    h5 = next(h for h in result["hypotheses"] if h["id"] == "H5")
    assert h5["actual"] == 0 and h5["ci95"] == [0.0, 0.0]  # reranking within depth cannot change recall@depth


def test_real_run_refuses_without_predictions():
    with pytest.raises(PreregistrationError, match="predicted_by"):
        check_preregistration("slice-retrieval", load_config("slice-retrieval"))


def test_agent_attributed_or_uncommitted_predictions_are_refused(tmp_path, monkeypatch):
    config = load_config("slice-retrieval")
    preds = {h["id"]: {"direction": ">", "min": 0, "max": 1} for h in config["hypotheses"]}
    (tmp_path / "slice-retrieval.yaml").write_text(
        yaml.safe_dump({"predicted_by": "agent", "predicted_on": "2026-11-30", "predictions": preds}), encoding="utf-8")
    monkeypatch.setattr(experiment, "PREDICTIONS", tmp_path)
    monkeypatch.setattr(experiment, "ROOT", tmp_path)
    monkeypatch.setattr(experiment, "_git", lambda *a: "")
    with pytest.raises(PreregistrationError) as exc:
        check_preregistration("slice-retrieval", config)
    assert "human learner" in str(exc.value) and "not committed" in str(exc.value)
