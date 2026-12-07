"""Phase 9 gates: auditable inventory mapping, research gaps, comparisons, exports that label proposals."""

import json
import shutil
from pathlib import Path

import yaml
from rdflib import Dataset, Graph

from aimkg import research
from aimkg.curation.expansion import mock_expansion_llm, propose_batch
from aimkg.curation.pipeline import CurationPaths
from aimkg.inventory import parse_spec
from aimkg.namespaces import MKG
from aimkg.paths import ROOT, Workspace


def test_inventory_report_lists_every_term(tmp_path):
    out = tmp_path / "inv.md"
    info = research.inventory_report(out)
    text = out.read_text(encoding="utf-8")
    assert info["summary"]["total"] == len(parse_spec())
    assert text.count("\n| ") - 1 == len(parse_spec())  # header row excluded
    assert "https://ai-mkg.example.org/id/bm25" in text


def test_research_gaps_are_reported(tmp_path):
    counts = research.write_research_gaps(tmp_path / "gaps.md")
    assert counts["unverified_sources"] >= 38 and counts["cqs_without_learner_answer"] == 18
    assert "dense-retrieval" in (tmp_path / "gaps.md").read_text(encoding="utf-8")


def test_comparison_reports_for_inventory_pairs(tmp_path):
    done = research.inventory_comparisons(tmp_path)
    reports = {e["term"]: e.get("report") for e in done}
    assert reports["OWL vs SHACL"] and (tmp_path / "owl--shacl.md").exists()
    assert "How to tell them apart" in (tmp_path / "owl--shacl.md").read_text(encoding="utf-8")


def test_exports_round_trip_and_label_proposals(tmp_path):
    ttl = research.export("ttl", "proposed", tmp_path)
    assert ttl.read_text(encoding="utf-8").startswith("# AI-MKG export, layer=proposed: contains UNREVIEWED")
    assert len(Graph().parse(ttl)) > 1000
    assert len(Graph().parse(research.export("jsonld", "proposed", tmp_path), format="json-ld")) > 1000
    ds = Dataset()
    ds.parse(research.export("trig", "proposed", tmp_path), format="trig")
    assert {str(g.identifier).rsplit("/", 1)[-1] for g in ds.graphs()} >= {"ontology", "proposed", "meta", "owl-rl"}
    trusted = Graph().parse(research.export("ttl", "approved", tmp_path))
    assert not [o for o in trusted.objects(None, MKG.reviewStatus) if str(o) != "approved"]


def test_triage_only_dispositions_without_drafting(tmp_path):
    shutil.copytree(Path(__file__).parents[1] / "fixtures" / "shapes" / "valid", tmp_path / "ws")
    shutil.copy(ROOT / "inventory" / "dispositions.yaml", tmp_path / "d.yaml")
    paths = CurationPaths(raw=tmp_path / "raw", ingest=tmp_path / "ingest", staging=tmp_path / "staging",
                          workspace=Workspace.at(tmp_path / "ws"), dispositions=tmp_path / "d.yaml")
    r = propose_batch(mock_expansion_llm(), count=8, sections=["Principles"], paths=paths, triage_only=True)
    staged = paths.staging / r.run_id
    assert not list((staged / "cards").glob("*.yaml"))
    disp = yaml.safe_load((staged / "dispositions.yaml").read_text(encoding="utf-8"))["dispositions"]
    assert all(d["disposition"] in ("excluded", "mapped") for d in disp.values())
    assert yaml.safe_load((staged / "candidates.yaml").read_text(encoding="utf-8"))["candidates"]
    assert json.loads((paths.runs / f"{r.run_id}.json").read_text(encoding="utf-8"))["config"]["triage_only"]
