"""Phase 5 gates: templates answer fixture questions, inferred facts carry derivation metadata,
contradictions are detected, unknown is distinguished from false."""

from pathlib import Path

import pytest
from rdflib import Graph
from rdflib.namespace import RDF

from aimkg.access import FALSE, TRUE, UNKNOWN, applicability, ask, materialize, run_template, templates
from aimkg.graphs import with_ontology
from aimkg.namespaces import ENT, GRAPH, MKG
from aimkg.reasoning import REASONER, reason

FIX = Path(__file__).parents[1] / "fixtures"


def test_every_template_parses_and_runs(cq_graph):
    params = {"problem": "problem-hallucination", "target": "pattern-hybrid", "quality": "qa-latency",
              "conditions": ["condition/cond-strict-latency"]}
    for t in templates().values():
        run_template(cq_graph, t.id, **{p: params[p] for p in t.params})


def test_templates_answer_fixture_questions(cq_graph):
    assert {r["id"] for r in run_template(cq_graph, "problem-to-pattern", problem="problem-leak")} == {"pattern-acl-filter"}
    alts = run_template(cq_graph, "alternatives", target="tech-large-model")
    assert alts[0]["id"] == "tech-small-model" and "mayImprove qa-cost" in alts[0]["effects"]
    gaps = {r["id"] for r in run_template(cq_graph, "evidence-gaps")}
    assert "qa-latency" in gaps and "tech-cache" not in gaps  # tech-cache's only claim cites a verified source


def test_contradiction_detection(tmp_path):
    g = Graph().parse(data="""
        @prefix mkg: <https://ai-mkg.example.org/ontology#> . @prefix ent: <https://ai-mkg.example.org/id/> .
        ent:x mkg:id "x" . ent:q mkg:id "q" . ent:c mkg:id "c" .
        ent:a1 a mkg:Assertion ; mkg:id "a1" ; mkg:assertionSubject ent:x ; mkg:assertionPredicate mkg:mayImprove ; mkg:assertionObject ent:q .
        ent:a2 a mkg:Assertion ; mkg:id "a2" ; mkg:assertionSubject ent:x ; mkg:assertionPredicate mkg:mayDegrade ; mkg:assertionObject ent:q .
        ent:a3 a mkg:Assertion ; mkg:id "a3" ; mkg:assertionSubject ent:x ; mkg:assertionPredicate mkg:mayDegrade ; mkg:assertionObject ent:q ; mkg:condition ent:c .
    """, format="turtle")
    rows = run_template(with_ontology(g), "contradictions")
    assert {(r["a1id"], r["a2id"], r["kind"]) for r in rows} == {("a1", "a2", "same-conditions"), ("a1", "a3", "different-conditions")}
    rule = materialize(g).graph(GRAPH["inferred/rule/potential-contradiction"])
    assert (ENT.a1, MKG.potentiallyContradicts, ENT.a2) in rule and (ENT.a1, MKG.potentiallyContradicts, ENT.a3) not in rule


def test_inferred_facts_retain_derivation_metadata(cq_fixture):
    ds = materialize(cq_fixture.proposed)
    meta = ds.graph(GRAPH["inferred/meta"])
    owl_rl = ds.graph(GRAPH["inferred/owl-rl"])
    assert (ENT["pattern-acl-filter"], MKG.realizedBy, ENT["p-least-privilege"]) in owl_rl
    assert str(meta.value(GRAPH["inferred/owl-rl"], MKG.reasoner)) == REASONER
    assert meta.value(GRAPH["inferred/owl-rl"], MKG.inputHash) is not None
    dist = ds.graph(GRAPH["inferred/rule/distinguished-from"])
    assert (ENT["tech-search"], MKG.distinguishedFrom, ENT["tech-keyword"]) in dist
    derivations = [d for d in meta.subjects(RDF.type, MKG.Derivation)
                   if meta.value(d, RDF.subject) == ENT["tech-search"] and meta.value(d, RDF.object) == ENT["tech-keyword"]]
    assert derivations and str(meta.value(derivations[0], MKG.rule)) == "distinguished-from"
    # inferred triples never leak back into the authored graph
    assert (ENT["tech-search"], MKG.distinguishedFrom, ENT["tech-keyword"]) not in cq_fixture.proposed


def test_contested_rule(cq_fixture):
    g = materialize(cq_fixture.proposed).graph(GRAPH["inferred/rule/contested-assertion"])
    assert set(g.subjects(MKG.evidenceState, None)) == {ENT["assertion/a4"]}


@pytest.mark.parametrize(("s", "p", "o", "expected"), [
    (ENT["arch-rag"], RDF.type, MKG.KnowledgeEntity, TRUE),       # entailed via subclass
    (ENT["arch-rag"], RDF.type, MKG.Principle, FALSE),            # disjoint meta-classes
    (ENT["arch-rag"], MKG.complements, ENT["concept-kg"], UNKNOWN),  # not stated: unknown, not false
])
def test_unknown_is_distinguished_from_false(cq_fixture, s, p, o, expected):
    assert ask(reason(cq_fixture.proposed).closure, s, p, o)[0] == expected


def test_applicability_is_three_valued(cq_graph):
    assert applicability(cq_graph, "arch-graphrag", "cond-strict-latency")[0] == "contraindicated"
    assert applicability(cq_graph, "arch-rag", "cond-strict-latency")[0] == UNKNOWN
