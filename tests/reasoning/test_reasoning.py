from pathlib import Path

import pytest
from rdflib import Graph
from rdflib.namespace import RDF, SKOS

from aimkg.graphs import ontology
from aimkg.namespaces import ENT, MKG
from aimkg.reasoning import PROFILE, reason

FIXTURES = Path(__file__).parents[1] / "fixtures" / "reasoning"


@pytest.fixture(scope="module")
def closed():
    result = reason(Graph().parse(FIXTURES / "consistent.ttl"))
    assert result.consistent, result.inconsistencies
    return result.closure


def test_ontology_parses_and_is_consistent():
    assert len(ontology()) > 100
    assert reason(Graph()).consistent
    assert PROFILE == "OWL 2 RL"


@pytest.mark.parametrize("triple", [
    (ENT.mcp, RDF.type, MKG.Standard),                     # Protocol subClassOf Standard
    (ENT.mcp, RDF.type, MKG.KnowledgeEntity),              # ... subClassOf KnowledgeEntity
    (ENT["acl-filter"], MKG.realizedBy, ENT["least-privilege"]),  # inverseOf
    (ENT["post-filter"], MKG.alternativeTo, ENT["acl-filter"]),   # SymmetricProperty
    (ENT.accuracy, MKG.measuredBy, ENT.recall),            # inverseOf
    (ENT.hybrid, SKOS.broader, ENT.search),                # subPropertyOf skos:broader
    (ENT.graphrag, SKOS.broader, ENT.rag),
], ids=["protocol-is-standard", "protocol-is-entity", "inverse-motivates", "symmetric-alternative",
        "inverse-measures", "specializes-broader", "variant-broader"])
def test_entailment(closed, triple):
    assert triple in closed


@pytest.mark.parametrize("triple", [
    (ENT.hybrid, MKG.specializes, ENT.retrieval),          # specializes is NOT transitive
    (ENT.rdf, MKG.prerequisiteOf, ENT.graphrag),           # prerequisiteOf is NOT transitive (use property paths)
    (ENT.hybrid, MKG.mayImprove, ENT.accuracy),            # assertions are never flattened into direct triples
    (ENT.rag, MKG.variantOf, ENT.graphrag),                # variantOf is not symmetric
], ids=["specializes-not-transitive", "prerequisite-not-transitive", "assertion-not-flattened",
        "variant-not-symmetric"])
def test_non_entailment(closed, triple):
    assert triple not in closed


def test_unknown_is_not_false(closed):
    # Open world: nothing says post-filter does NOT motivate anything; absence is "unknown", and the reasoner
    # must not derive a negative fact. There is no owl:NegativePropertyAssertion in the closure.
    from rdflib.namespace import OWL
    assert not list(closed.subjects(RDF.type, OWL.NegativePropertyAssertion))


@pytest.mark.parametrize("name", ["two-metaclasses", "domain-inference", "entity-is-assertion"])
def test_inconsistent_fixture_detected(name):
    result = reason(Graph().parse(FIXTURES / f"inconsistent-{name}.ttl"))
    assert not result.consistent
