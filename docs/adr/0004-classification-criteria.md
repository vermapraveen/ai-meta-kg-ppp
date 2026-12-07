# ADR 0004 — Classification criteria: one primary meta-class per entity

- Status: Proposed (learner decides; spec §3.2)
- Date: 2026-11-30

## Decision (proposed)
1. Every knowledge entity has exactly **one** primary meta-class, enforced by `owl:AllDisjointClasses`
   in `ontology/core.ttl` (Protocol is a subclass of Standard and inherits its disjointness).
2. The class is chosen with the tests in spec §3.2 (reproduced in `ontology/core.ttl` definitions).
3. Every card carries `classification_rationale`; SHACL requires it.
4. Secondary facets (e.g. "this anti-pattern is also commonly *experienced* as a problem") are expressed with
   relations (`mayCause`, `addresses`, `distinguished_from`), not with a second type.

## Borderline decisions in the Phase 3 seed (agent drafts — the learner confirms or flips)
| Entity | Drafted class | Alternative | Deciding test |
|---|---|---|---|
| Stale context | Problem | AntiPattern | It is an *observable condition*, not a *chosen solution*. The anti-pattern is "serving cached context without freshness checks", which `mayCause` stale context. |
| Context stuffing | AntiPattern | Problem | It is a *chosen* solution (put everything in the prompt) with an apparent benefit and a refactored solution. |
| RAG | Architecture | DesignPattern | Defined by a component composition (retriever + context assembly + generator); the *pattern* level is "ground before generate" (Principle). |
| GraphRAG | Architecture | DesignPattern | Same as RAG; `variantOf rag`. |
| Semantic search vs dense retrieval | both Technique; dense `specializes` semantic | synonyms | Semantic search is the goal (match meaning); dense retrieval is one way (single-vector embeddings). Sparse learned models (e.g. SPLADE) are semantic without being dense. |
| Knowledge graph | Concept | Architecture / Technology | It is a data-modeling idea realized by many technologies and used in many architectures. |
| Hallucination | Problem | Scenario | It is a recurring *condition*; a specific incident ("chatbot cited a non-existent policy") would be a Scenario. |
| Context provenance | DesignPattern | Practice | It is a system design solution (carry source metadata with every context item), not a team activity. |
| Data contract | Practice | Standard / DesignPattern | It is an agreement-and-enforcement *activity* between producer and consumer; ODCS is a Standard for writing them. |
| Semantic layer | Architecture | Technology | A component layer (metric definitions + query generation) realized by products such as dbt Semantic Layer or Cube. |

## Consequences
- Disjointness makes misclassification *detectable*: an entity typed twice is an inconsistency, not a silent merge.
- Some entities will feel forced into one box; the rationale field is where that tension is recorded.
