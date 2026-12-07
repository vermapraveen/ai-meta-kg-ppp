# ADR 0002 — Model knowledge entities as individuals, not classes

- Status: Proposed (learner decides; spec §3.4)
- Date: 2026-11-30

## Context
Is "RAG" a *thing* (an individual of the meta-class `Architecture`) or a *kind of thing* (a class whose
instances are particular RAG systems, with `GraphRAG` and `Self-RAG` as subclasses)? The choice determines
how variants work, what a reasoner can derive, and whether the ontology needs OWL 2 *punning*
(using the same IRI as both class and individual).

## Options
| | A. Individuals of meta-classes (proposed) | B. Entities as OWL classes | C. Punning (both) |
|---|---|---|---|
| Example | `ent:graphrag a mkg:Architecture ; mkg:variantOf ent:rag` | `ent:GraphRAG rdfs:subClassOf ent:RAG` | both triples on the same IRI |
| Attach properties (definition, forces, assertions) | Natural — they are just properties of an individual | Must be annotations or class-level restrictions; awkward for n-ary assertions | Works, but two interpretations of one IRI |
| Variants / specialization | Explicit, non-transitive object properties (`specializes`, `variantOf` ⊑ `skos:broader`) | `rdfs:subClassOf` — transitive, so every variant of a variant is a RAG | Either |
| Reasoning payoff | Meta-class typing, inverses, disjointness | Subsumption over concept hierarchies | Most, at the cost of comprehensibility |
| Describe real systems later | Add `mkg:Implementation` individuals linked by `hasImplementation` | Systems become instances of `ent:RAG` | Either |

## Decision (proposed)
Option A. Entities are individuals; meta-classes in `ontology/core.ttl` are the only OWL classes.
Specialization is an explicit, **non-transitive** property, because "GraphRAG is a kind of RAG" and
"Hybrid search is a kind of search" are curated, arguable claims — a transitive subclass axiom would
silently propagate every one of them.

## Consequences
- Simpler for SHACL (`sh:targetClass mkg:DesignPattern` just works) and for SKOS tooling.
- Transitive questions ("everything under search") use SPARQL property paths (`mkg:specializes+`), so the
  query author — not the reasoner — decides when transitivity is wanted.
- We give up DL subsumption over the concept hierarchy. Revisit if a competency question needs
  "classify this unseen system as a kind of RAG" (then consider option B for a small, well-defined module).

## Learner questions before accepting
1. Find one seed pair where `specializes` being transitive would yield a *wrong* conclusion.
2. What would `ent:RAG rdfs:subClassOf ent:Architecture` mean under option B, and why is that odd?
