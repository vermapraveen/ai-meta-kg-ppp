import pytest
import yaml

from aimkg.compile import CompileError, compile_workspace
from aimkg.namespaces import ENT, MKG
from aimkg.paths import Workspace


def _ws(tmp_path, cards, sources=None):
    (tmp_path / "cards").mkdir()
    (tmp_path / "cards" / "c.yaml").write_text(yaml.safe_dump({"cards": cards}), encoding="utf-8")
    if sources:
        (tmp_path / "sources.yaml").write_text(yaml.safe_dump({"sources": sources}), encoding="utf-8")
    return Workspace.at(tmp_path)


def test_approved_graph_contains_only_approved_records(cq_fixture):
    approved_ids = {str(o) for o in cq_fixture.approved.objects(None, MKG.id)}
    assert {"tech-cache", "qa-latency", "a1"} <= approved_ids
    assert not approved_ids & {"pattern-hybrid", "a4", "a5", "src-b"}


def test_approved_graph_has_no_links_to_unapproved_entities(cq_fixture):
    proposed_only = {s for s in cq_fixture.proposed.subjects(MKG.reviewStatus, None)} - {
        s for s in cq_fixture.approved.subjects(MKG.reviewStatus, None)}
    assert not any(o in proposed_only for o in cq_fixture.approved.objects())


def test_agent_cannot_self_approve(tmp_path):
    ws = _ws(tmp_path, [{"id": "x", "type": "Concept", "review": {"status": "approved", "reviewer": "agent"}}])
    with pytest.raises(CompileError, match="human reviewer"):
        compile_workspace(ws)


def test_empirical_relation_must_be_an_assertion(tmp_path):
    ws = _ws(tmp_path, [{"id": "x", "type": "Concept", "relations": {"may_improve": ["y"]}}])
    with pytest.raises(CompileError, match="assertions"):
        compile_workspace(ws)


def test_unknown_card_key_rejected(tmp_path):
    ws = _ws(tmp_path, [{"id": "x", "type": "Concept", "defintion": "typo"}])
    with pytest.raises(CompileError, match="unknown keys"):
        compile_workspace(ws)


def test_distinction_declared_once(tmp_path):
    ws = _ws(tmp_path, [
        {"id": "a", "type": "Concept", "distinguished_from": [{"entity": "b", "criterion": "c"}]},
        {"id": "b", "type": "Concept", "distinguished_from": [{"entity": "a", "criterion": "c"}]},
    ])
    with pytest.raises(CompileError, match="declared twice"):
        compile_workspace(ws)


def test_duplicate_ids_rejected(tmp_path):
    ws = _ws(tmp_path, [{"id": "x", "type": "Concept"}, {"id": "x", "type": "Concept"}])
    with pytest.raises(CompileError, match="duplicate"):
        compile_workspace(ws)


def test_approved_assertion_citing_lead_source_is_blocked(tmp_path):
    human = {"status": "approved", "reviewer": "learner"}
    ws = _ws(tmp_path, [
        {"id": "x", "type": "Technique", "review": human, "assertions": [
            {"id": "ax", "predicate": "mayImprove", "object": "y", "review": human,
             "evidence": [{"source": "s", "stance": "supports"}]}]},
        {"id": "y", "type": "QualityAttribute", "review": human},
    ], sources=[{"id": "s", "type": "Book", "title": "t", "status": "lead"}])
    result = compile_workspace(ws)
    assert ("assertion/ax", "cites an unverified source") in result.blocked
    assert (ENT["assertion/ax"], None, None) not in result.approved


def test_compilation_is_deterministic(cq_fixture):
    from rdflib.compare import isomorphic
    again = compile_workspace(Workspace.at(__import__("pathlib").Path(__file__).parents[1] / "fixtures" / "cq"))
    assert isomorphic(again.proposed, cq_fixture.proposed)
