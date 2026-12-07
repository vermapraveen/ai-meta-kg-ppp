"""Regression gates for the curated seed graph (spec Phase 3)."""

import pytest
from rdflib.namespace import RDF

from aimkg.compile import compile_workspace
from aimkg.gates import manifest, review_queue
from aimkg.graphs import with_ontology
from aimkg.namespaces import ENT, MKG
from aimkg.paths import SEED
from aimkg.queries import check, load_questions
from aimkg.reasoning import reason
from aimkg.validate import validate


@pytest.fixture(scope="module")
def seed():
    return compile_workspace(SEED)


def test_seed_matches_manifest(seed):
    entries = manifest()
    assert len(entries) == 40 and len({e["id"] for e in entries}) == 40
    types = {i: c["type"] for i, c in seed.entities.items()}
    assert all(types.get(e["id"]) == e["type"] for e in entries)  # expansion batches may add entities (Phase 8)
    assert sum(1 for e in entries if e.get("slice")) == 10


def test_seed_is_shacl_valid(seed):
    report = validate(seed.proposed)
    assert report.conforms, "\n".join(map(str, report.violations))


def test_seed_is_consistent_and_inverse_entailments_hold(seed):
    r = reason(seed.proposed)
    assert r.consistent, r.inconsistencies
    assert (ENT["permission-aware-retrieval"], MKG.realizedBy, ENT["least-privilege"]) in r.closure
    assert (ENT["latency"], MKG.measuredBy, ENT["p95-latency"]) in r.closure


@pytest.mark.parametrize("cq", [q for q in load_questions() if q.expected("seed") is not None], ids=lambda q: q.id)
def test_seed_competency_question(seed, cq):
    ok, actual, expected = check(with_ontology(seed.proposed), cq, "seed")
    assert ok, f"{cq.id}: expected {expected}, got {actual}"


def test_nothing_agent_drafted_is_trusted(seed):
    assert not list(seed.approved.subjects(RDF.type, MKG.Assertion))
    assert not [s for s in seed.approved.subjects(MKG.reviewStatus, None)]


def test_no_learner_owned_fields_filled_by_agent(seed):
    for card in seed.entities.values():
        if card.get("drafted_by", "agent") == "agent":
            assert not (card.get("learning") or {}).get("status"), card["id"]


def test_review_queue_lists_every_seed_entry():
    text = review_queue()
    assert all(f"| {e['id']}" in text for e in manifest())
