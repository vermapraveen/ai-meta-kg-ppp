# ADR 0003 — OWL 2 RL profile with the owlrl reasoner

- Status: Proposed (learner decides; spec §3.4 "profile before reasoner")
- Date: 2026-11-30

## Context
OWL 2 defines profiles trading expressivity for tractable reasoning. The reasoner must match the profile:
ELK supports only OWL 2 EL; HermiT supports full OWL 2 DL (Java); OWL 2 RL can be executed as forward-chaining
rules (owlrl in Python, or a triple store such as RDFox/GraphDB).

## What the ontology actually needs
Subclass hierarchy, domain/range typing, inverse, symmetric and sub-properties, functional properties,
disjointness (`owl:AllDisjointClasses`). No existential restrictions in superclass position, no cardinality
reasoning, no nominals. That is squarely OWL 2 RL.

| Option | Fits our axioms | Detects disjointness clashes | Stack | Notes |
|---|---|---|---|---|
| **OWL 2 RL + owlrl (proposed)** | Yes | Yes (`cax-adc`, `cax-dw`) | Pure Python, already a pySHACL dependency | Materializes; easy to inspect closure |
| OWL 2 EL + ELK | No: EL lacks inverse and symmetric properties, functional props | Partially | Java (OWL API) | Excellent for huge taxonomies (SNOMED-style) |
| OWL 2 DL + HermiT | Yes (superset) | Yes | Java 11 available locally | Overkill now; reconsider if we add class expressions |

## Decision (proposed)
OWL 2 RL, reasoner `owlrl` (version recorded in every reasoning result, see `aimkg reason`).
Closure is computed with `axiomatic_triples=False` to keep the inferred graph readable.

## Consequences
- RL is *incomplete* for some DL entailments; acceptable because we only use RL-safe axioms
  (tests in `tests/reasoning/` pin the entailments we rely on).
- Keep new axioms inside RL: avoid `owl:someValuesFrom` on the right of `rdfs:subClassOf`, `owl:unionOf`
  in superclass position, and cardinalities other than 0/1 max.
- HermiT remains available (Java 11 present) for a later DL cross-check (differential test idea for Phase 7).

## Learner questions before accepting
1. Why does `rdfs:range mkg:QualityAttribute` on `mkg:measures` *not* reject a Metric that "measures" a Problem?
   What happens instead? (The same mechanism, for the domain of `motivates`, is shown in
   `tests/fixtures/reasoning/inconsistent-domain-inference.ttl`.)
2. Which seed question could a DL reasoner answer that RL cannot?
