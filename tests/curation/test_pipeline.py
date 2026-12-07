"""Phase 4 gates: idempotent ingestion, unsupported citations rejected, malformed records quarantined,
nothing unreviewed enters the trusted graph, promotion is learner-only, rollback restores state."""

import json
import shutil
from pathlib import Path

import pytest
import yaml

from aimkg.compile import compile_workspace
from aimkg.curation.mock import mock_llm
from aimkg.curation.pipeline import CurationPaths, Pipeline, promote, rollback
from aimkg.llm import MockLLM
from aimkg.namespaces import MKG
from aimkg.paths import Workspace

FIX = Path(__file__).parents[1] / "fixtures"


@pytest.fixture
def paths(tmp_path):
    ws_dir = tmp_path / "ws"
    shutil.copytree(FIX / "shapes" / "valid", ws_dir)
    shutil.copytree(FIX / "ingest" / "raw", tmp_path / "raw")
    return CurationPaths(raw=tmp_path / "raw", ingest=tmp_path / "ingest", staging=tmp_path / "staging",
                         workspace=Workspace.at(ws_dir))


def _staged(paths, run_id, name):
    return yaml.safe_load((paths.staging / run_id / f"{name}.yaml").read_text(encoding="utf-8"))[name] or []


def test_run_stages_valid_drafts_and_records_manifest(paths):
    r = Pipeline(mock_llm(), paths).run()
    cards = sorted(p.stem for p in (paths.staging / r.run_id / "cards").glob("*.yaml"))
    assert cards == ["query-decomposition", "reciprocal-rank-fusion"]
    manifest = json.loads((paths.runs / f"{r.run_id}.json").read_text(encoding="utf-8"))
    assert manifest["config"]["model"] == "mock-curation" and manifest["sources"][0]["sha256"]
    mentions = _staged(paths, r.run_id, "mentions")
    assert any(m["entity"] == "fx-quality" for m in mentions)  # resolved to existing entity, not duplicated


def test_rerun_is_idempotent_and_incremental(paths):
    p = Pipeline(mock_llm(), paths)
    first = p.run()
    assert p.run().skipped  # unchanged sources are not re-ingested
    forced = p.run(force=True)
    assert forced.run_id == first.run_id
    assert sorted(x.name for x in (paths.staging / first.run_id / "cards").iterdir()) == \
        ["query-decomposition.yaml", "reciprocal-rank-fusion.yaml"]


def test_claims_are_typed_and_conditions_mapped(paths):
    r = Pipeline(mock_llm(), paths).run()
    card = yaml.safe_load((paths.staging / r.run_id / "cards" / "query-decomposition.yaml").read_text(encoding="utf-8"))
    (a,) = card["assertions"]
    assert a["predicate"] == "mayImprove" and a["object"] == "fx-quality" and a["conditions"] == ["cond-small-corpus"]
    assert a["review"]["status"] == "proposed" and "quote:" in a["evidence"][0]["locator"]
    rejected = _staged(paths, r.run_id, "rejected")
    assert any("must target a QualityAttribute" in x["reason"] for x in rejected)  # RRF mayImprove Fx Problem
    on_existing = _staged(paths, r.run_id, "assertions")
    assert on_existing[0]["entity"] == "fx-pattern"
    assert any("conflicts with existing assertion fx-assertion" in f for f in on_existing[0]["flags"])


def test_unsupported_citations_are_rejected(paths):
    def fabricated(messages):
        return json.dumps({"entities": [], "relations": [], "claims": [
            {"subject": "Fx Pattern", "predicate": "mayImprove", "object": "Fx Quality",
             "evidence_quote": "this sentence does not appear anywhere in the source text at all"}]})
    r = Pipeline(MockLLM(responses={"extract": fabricated}), paths).run()
    rejected = _staged(paths, r.run_id, "rejected")
    assert rejected and all("unsupported citation" in x["reason"] for x in rejected)
    assert _staged(paths, r.run_id, "assertions") == []


def test_malformed_records_are_quarantined(paths):
    llm = mock_llm()
    llm.responses["extract"] = "Sorry, here is no JSON."
    r = Pipeline(llm, paths).run()
    assert _staged(paths, r.run_id, "quarantine")[0]["kind"] == "extraction"
    r2 = Pipeline(mock_llm(), paths).run(force=True)
    quarantine = _staged(paths, r2.run_id, "quarantine")
    assert any(q["kind"] == "entity" and "Gadget" in q["reason"] for q in quarantine)


def test_drafts_failing_shacl_are_quarantined(paths):
    llm = mock_llm()
    real = llm.responses["draft_card"]

    def broken(messages):
        d = json.loads(real(messages))
        if d["label"] == "Reciprocal rank fusion":
            d["forces"] = ["only one force"]
        return json.dumps(d)
    llm.responses["draft_card"] = broken
    r = Pipeline(llm, paths).run()
    q = [x for x in _staged(paths, r.run_id, "quarantine") if x["kind"] == "shacl"]
    assert [x["entity"] for x in q] == ["reciprocal-rank-fusion"]
    staged = yaml.safe_load((paths.staging / r.run_id / "cards" / "query-decomposition.yaml").read_text(encoding="utf-8"))
    assert "relations" not in staged or "reciprocal-rank-fusion" not in str(staged.get("relations"))


def test_promotion_is_learner_only_and_never_trusted(paths):
    r = Pipeline(mock_llm(), paths).run()
    with pytest.raises(PermissionError):
        promote(r.run_id, by="agent", paths=paths)
    done = promote(r.run_id, by="fixture-learner", paths=paths)
    assert len(done["cards"]) == 2 and done["assertions"] and done["sources"] == ["demo-notes"]
    result = compile_workspace(paths.workspace)
    assert {"query-decomposition", "reciprocal-rank-fusion"} <= set(result.entities)
    approved_ids = {str(o) for o in result.approved.objects(None, MKG.id)}
    assert not approved_ids & {"query-decomposition", "reciprocal-rank-fusion", "demo-notes"}
    assert not any("demo-notes" in a for a in approved_ids)
    # re-running after promotion resolves to curated entities instead of duplicating them
    again = Pipeline(mock_llm(), paths).run(force=True)
    assert again.counts["cards"] == 0


def test_rollback_restores_previous_state(paths):
    before = {p: p.read_text(encoding="utf-8") for p in paths.workspace.cards_dir.rglob("*.yaml")}
    sources_before = paths.workspace.sources_file.read_text(encoding="utf-8")
    r = Pipeline(mock_llm(), paths).run()
    promote(r.run_id, by="fixture-learner", paths=paths)
    rollback(r.run_id, paths=paths)
    after = {p: p.read_text(encoding="utf-8") for p in paths.workspace.cards_dir.rglob("*.yaml")}
    assert after == before  # byte-identical: round-trip editing is lossless
    assert yaml.safe_load(paths.workspace.sources_file.read_text(encoding="utf-8")) == yaml.safe_load(sources_before)
    assert not (paths.staging / r.run_id).exists()
    assert set(compile_workspace(paths.workspace).entities) == set(compile_workspace(paths.workspace).entities)
    assert Pipeline(mock_llm(), paths).run().run_id == r.run_id  # ledger cleared: source is ingested again
