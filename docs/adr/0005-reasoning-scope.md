# ADR 0005 — Reasoning scope: what OWL does, what SPARQL does, what nobody does

- Status: Proposed (learner decides; spec §3.4)
- Date: 2026-11-30

## Decision (proposed)
| Question type | Mechanism | Example |
|---|---|---|
| Meta-class typing, taxonomy | OWL 2 RL entailment | MCP is a Protocol, therefore a Standard, therefore a KnowledgeEntity |
| Inverse / symmetric / sub-properties | OWL 2 RL entailment | `motivates` implies `realizedBy`; `alternativeTo` is symmetric; `specializes` is a sub-property of `skos:broader` |
| Misclassification, contradictory typing | OWL 2 RL consistency | Typed both Problem and Scenario: inconsistent |
| Structural completeness | SHACL (no inference) | Missing forces, dangling reference, prerequisite cycle |
| Transitive learning paths, "everything under X" | SPARQL property paths | `?x mkg:prerequisiteOf+ ent:graphrag` |
| Empirical claims (`mayImprove`, `mayDegrade`, `mayCause`) | SPARQL over qualified `Assertion` resources, filtered by review status, conditions and evidence | CQ01, CQ02, CQ17 |
| Is the claim *true*? | **Nothing in the graph.** Only evidence and experiments (Phase 7) | Does hybrid search improve Recall@10 on SciFact? Run it. |

## Rationale
Empirical relations are n-ary (subject, predicate, object, *conditions*, *metric*, *evidence*). Flattening them into
direct triples would let a reasoner chain conditional, contested claims into unconditional conclusions.
They are therefore declared as `mkg:EmpiricalRelation`s, forbidden as direct triples by SHACL, and never
materialized by the reasoner (tested in `tests/reasoning/test_reasoning.py::test_non_entailment`).

## Open world
A query returning no rows means "not recorded", not "false" (CQ07 and `aimkg cq` say so explicitly).
The reasoner never derives negative facts.

## Consequences
- Derived conclusions over assertions (Phase 5) are SPARQL rules whose output carries derivation metadata.
- Passing SHACL or a consistency check never upgrades an entity's `evidenceStatus`.

## Learner questions before accepting
1. Which CQ would give a misleading answer if `mayImprove` were declared transitive?
2. Why is "no contraindication recorded" (CQ07) weaker than "suitable"?
