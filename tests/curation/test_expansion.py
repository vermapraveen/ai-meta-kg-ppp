"""Phase 8 gates: batches pass earlier gates, dispositions are learner-promoted, merges never break ids."""

import shutil
from pathlib import Path

import pytest
import yaml
from rdflib.namespace import DCTERMS, OWL

from aimkg.compile import CompileError, compile_workspace
from aimkg.curation.expansion import batch_checks, mock_expansion_llm, propose_batch, select_terms
from aimkg.curation.merge import merge
from aimkg.curation.pipeline import CurationPaths, promote, rollback
from aimkg.namespaces import ENT, MKG
from aimkg.paths import ROOT, Workspace

FIX = Path(__file__).parents[1] / "fixtures"


@pytest.fixture
def paths(tmp_path):
    shutil.copytree(FIX / "shapes" / "valid", tmp_path / "ws")
    shutil.copy(ROOT / "inventory" / "dispositions.yaml", tmp_path / "dispositions.yaml")
    return CurationPaths(raw=tmp_path / "raw", ingest=tmp_path / "ingest", staging=tmp_path / "staging",
                         workspace=Workspace.at(tmp_path / "ws"), dispositions=tmp_path / "dispositions.yaml")


def test_term_selection_prioritises_sections_and_skips_dispositioned(paths):
    terms = select_terms(compile_workspace(paths.workspace).entities, 5, ["Principles"], paths.dispositions)
    assert len(terms) == 5 and {t.section for t in terms} == {"Principles"}


def test_batch_stages_valid_drafts_and_dispositions(paths):
    r = propose_batch(mock_expansion_llm(), count=12, sections=["Principles", "Quality"], paths=paths)
    staged = sorted(p.stem for p in (paths.staging / r.run_id / "cards").glob("*.yaml"))
    disp = yaml.safe_load((paths.staging / r.run_id / "dispositions.yaml").read_text(encoding="utf-8"))["dispositions"]
    assert staged and r.counts["terms"] == 12
    assert all(d["canonical_id"] in staged for d in disp.values() if d["note"].startswith("new entity"))
    assert any(d["disposition"] == "excluded" for d in disp.values())  # "determinism where possible / ..." is a combo
    card = yaml.safe_load((paths.staging / r.run_id / "cards" / f"{staged[0]}.yaml").read_text(encoding="utf-8"))
    assert card["evidence_status"] == "unsupported" and card["sources"] == [] and card["review"]["status"] == "proposed"


def test_promoted_batch_passes_earlier_gates_and_rolls_back(paths):
    before = paths.dispositions.read_text(encoding="utf-8")
    r = propose_batch(mock_expansion_llm(), count=10, sections=["Principles"], paths=paths)
    done = promote(r.run_id, by="fixture-learner", paths=paths)
    assert done["cards"] and done["dispositions"]
    checks = batch_checks(paths.workspace)
    assert checks["shacl_violations"] == 0 and checks["consistent"] and not checks["duplicate_labels"]
    rollback(r.run_id, paths=paths)
    assert paths.dispositions.read_text(encoding="utf-8") == before


def test_merge_keeps_old_id_resolvable(paths):
    merge("fx-algorithm", "fx-pattern", by="fixture-learner", ws=paths.workspace)
    result = compile_workspace(paths.workspace)
    assert "fx-algorithm" not in result.entities
    g = result.proposed
    assert (ENT["fx-algorithm"], OWL.deprecated, None) in g
    assert (ENT["fx-algorithm"], DCTERMS.isReplacedBy, ENT["fx-pattern"]) in g
    assert "Fx Algorithm" in result.entities["fx-pattern"]["aliases"]
    # the prerequisite edge that pointed at fx-algorithm now points at its replacement's merged card
    assert not list(g.triples((ENT["fx-algorithm"], MKG.prerequisiteOf, None)))
    assert (ENT["fx-pattern"], MKG.prerequisiteOf, ENT["fx-pattern"]) not in g
    assert batch_checks(paths.workspace)["shacl_violations"] == 0


def test_redirected_id_cannot_be_reused(paths):
    merge("fx-algorithm", "fx-pattern", by="fixture-learner", ws=paths.workspace)
    (paths.workspace.cards_dir / "reuse.yaml").write_text(yaml.safe_dump({"id": "fx-algorithm", "type": "Concept"}),
                                                           encoding="utf-8")
    with pytest.raises(CompileError, match="redirected"):
        compile_workspace(paths.workspace)


def test_merge_is_learner_only(paths):
    with pytest.raises(PermissionError):
        merge("fx-algorithm", "fx-pattern", by="agent", ws=paths.workspace)
