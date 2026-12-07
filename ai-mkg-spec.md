# AI Engineering Meta Knowledge Graph (AI-MKG)

## 1. Mission
Build an extensible, evidence-aware semantic knowledge graph of AI engineering principles, patterns, practices, technologies, problems, metrics and tests. Enable discovery, architectural decision support, comparison and reproducible experimentation. Use the graph itself as a reference implementation of semantic and context engineering.

**Dual purpose.** The graph is both a product and a learning instrument. Its primary success criterion is that the learner develops in-depth, defensible understanding of the principles, practices and patterns it contains — the ability to explain *why* a pattern exists, *when not* to use it, *what it trades away* and *how to tell* whether it worked. A large graph the learner cannot explain is a failure; a small graph the learner can defend is a success.

## 2. Roles and working agreement

### 2.1 Roles
- **Implementing agent** (any coding agent or human contributor): scaffolding, tooling, ontology plumbing, SHACL shapes, pipelines, test harnesses, CI, retrieval and evaluation code, *drafts* of entity cards.
- **Learner / curator** (the owner of this repository): the decisions that produce understanding. The learner owns:
  - classification of each entity (with written rationale, §3.3);
  - approval or rewrite of every definition, forces section and "distinguish from" entry;
  - at least one qualified `Assertion` per entity, written after reading the primary source (§5);
  - answers to competency questions *before* the corresponding query is executed;
  - hypotheses and predictions *before* each experiment is run (§4, Phase 7);
  - promotion of assertions from the proposal graph to the approved graph.

The agent may draft any of the learner-owned artifacts, but drafts stay in `data/proposed/` with `reviewStatus = proposed` and `draftedBy = agent` until the learner reviews them. The agent must never self-approve.

### 2.2 Learner loop (applies to every entity)
1. **Read** — agent provides the primary-source pointer (§5); learner reads it.
2. **Classify** — learner selects the meta-class and writes the classification rationale.
3. **Explain** — learner writes or approves definition, forces, when-not-to-use, distinguish-from and a self-test question.
4. **Assert** — learner writes ≥1 qualified `Assertion` with conditions and a source locator.
5. **Predict** — for entities with a runnable test or experiment, learner records a prediction before execution.
6. **Verify** — run the competency query / test / experiment; compare with the prior answer or prediction; record the delta and what was learned.

Each step advances the entity's `learningStatus` (§3.4).

### 2.3 Implementation rules
- Execute phases sequentially. Maintain `STATUS.md` with completed deliverables, test results, blockers, next steps and a learner-review queue. Do not mark a phase complete until its acceptance gates pass.
- Go deep before going wide: complete the vertical slice (Phase 2) before the 40-concept seed (Phase 3); expand only after validation. The final phase must cover the entire inventory (§6), not just the seed set.
- Use public or synthetic data; never ingest employer-confidential material without authorization.
- Prefer reproducible scripts, pinned dependencies, local execution and automated CI. Provide a README, setup commands, example queries and tests at every phase.
- Never invent citations, benchmark results or evidence. LLM-generated claims remain proposals until verified. Record uncertainty and unresolved questions.

## 3. Architecture and semantic model
Use RDF/Turtle as canonical representation, OWL 2 for formal semantics, SHACL for graph validation, SKOS for vocabulary organization and PROV-O for provenance. Start with Python, RDFLib, pySHACL and pytest; add an OWL reasoner, Apache Jena Fuseki and hybrid search as needed. Keep adapters replaceable.

Separate four layers: scientific foundations; engineering domains; application architectures; cross-cutting engineering concerns. Support multiple domain memberships and lifecycle tags (discover, design, implement, validate, deploy, operate, optimize, research). Do not duplicate entities across categories.

### 3.1 Meta-ontology classes
Concept, Principle, Practice, DesignPattern, AntiPattern, Algorithm, Technique, Technology, Standard, Protocol, Architecture, ApplicationType, EngineeringDomain, Problem, Scenario, QualityAttribute, Constraint, Tradeoff, Metric, TestPattern, TestCase, TestOracle, Dataset, Benchmark, Experiment, Hypothesis, Prediction, Implementation, ResearchPaper, Evidence, Assertion, ApplicabilityCondition.

### 3.2 Classification criteria
Overlapping classes must be separable by written criteria, otherwise classification becomes arbitrary. Use these tests; record borderline cases as ADRs.

| Class | Test |
|---|---|
| Principle | Normative, technology-agnostic guidance ("prefer X", "never Y"). Cannot be implemented directly; it *motivates* patterns and practices. |
| DesignPattern | Named, reusable solution to a recurring problem in a context, resolving identifiable forces. Implementation-agnostic; has variants. |
| AntiPattern | A commonly chosen solution that appears attractive but whose consequences are net negative; must name a refactored solution. |
| Practice | A recurring human or process activity performed by a team (e.g. golden-dataset curation, review gates). |
| Technique | A concrete method applied *within* a solution; narrower than a pattern, less precisely specified than an algorithm. |
| Algorithm | A precisely specified procedure with defined inputs, outputs and parameters (e.g. BM25, HNSW, RRF). |
| Technology | A specific product, library, engine or service (e.g. HermiT, Qdrant, pySHACL). |
| Standard / Protocol | A published specification (e.g. OWL 2, SHACL, MCP). |
| Architecture | A composition of components and their interactions (e.g. RAG, GraphRAG). |
| ApplicationType | A category of end-user system (e.g. RAG chatbot, copilot). |
| Problem | An observable undesirable condition (e.g. hallucination, stale context). |
| Scenario | A concrete, situated story that instantiates one or more problems. |
| QualityAttribute | A property a system can have to a greater or lesser degree (e.g. latency, groundedness). |
| Metric | An operationalized measurement of a quality attribute, with unit, direction and calculation. |

Known borderline cases requiring rationale in Phase 3: stale context (Problem vs AntiPattern), RAG (Architecture vs DesignPattern), semantic search vs dense retrieval (overlap vs specialization), knowledge graph (Concept vs Architecture vs Technology), hallucination (Problem vs Scenario), context stuffing (AntiPattern vs Problem).

### 3.3 Relations
`addresses`, `mayImprove`, `mayDegrade`, `mayCause`, `requires`, `dependsOn`, `complements`, `conflictsWith`, `alternativeTo`, `specializes`, `variantOf`, `motivates`, `realizedBy`, `implements`, `conformsTo`, `belongsToDomain`, `applicableWhen`, `contraindicatedWhen`, `measuredBy`, `validatedBy`, `supportedBy`, `contradictedBy`, `comparedWith`, `distinguishedFrom`, `prerequisiteOf`, `hasImplementation`, `hasEvidence`.

- `specializes` / `variantOf`: pattern and architecture families (Hybrid search `specializes` Search; GraphRAG `variantOf` RAG). Decide in the Phase 1 modeling ADR whether these map to `skos:broader`, a custom property, or `rdfs:subClassOf`.
- `motivates` (Principle → Pattern/Practice) and inverse `realizedBy`: the primary carrier of *why*.
- `distinguishedFrom` (symmetric): near-neighbour concepts that learners commonly confuse; each edge carries a one-sentence distinguishing criterion.
- `prerequisiteOf`: drives learning paths; must be acyclic (SHACL/SPARQL check).

Define direction, domain/range, inverse and symmetry only where justified. Do not declare empirical relations transitive or universally true. Use qualified Assertion resources with subject, predicate, object, conditions, evidence, source locator, review status, creation date and provenance. Keep proposed, reviewed and inferred statements distinguishable; only promote approved assertions into the trusted reasoning graph. OWL open-world semantics do not imply that missing facts are false. SHACL validates structure, not empirical truth. Use separate named graphs for proposals, approved assertions and inferred results.

### 3.4 Modeling and reasoning scope (decide in Phase 1)
- **Classes vs individuals ADR.** Decide whether concepts such as "RAG" are *individuals* of a meta-class (e.g. `:RAG a :Architecture`) with variants linked via `specializes`/`variantOf`, or *classes* with variants as subclasses. Default recommendation: individuals plus SKOS/custom hierarchy, avoiding OWL punning unless a concrete competency question requires class-level reasoning. Record the trade-off explicitly.
- **What OWL reasoning will and will not do.** Realistic entailments: meta-class taxonomy, domain/range typing, inverse and symmetric properties, disjointness violations, consistency. Empirical relations (`mayImprove`, `mayDegrade`, `mayCause`) are n-ary and condition-dependent; they are represented as `Assertion` resources and are **not** OWL-reasoned. Evidence-aware conclusions over them are produced by SPARQL rules/queries with derivation metadata, not by DL entailment.
- **Profile before reasoner.** Select the OWL 2 profile first (EL, QL, RL or DL), then the reasoner: ELK supports only OWL 2 EL; HermiT supports full OWL 2 DL; RL rules can be executed in a rule engine or triple store. Record profile, reasoner and version.

### 3.5 Entity contract
**Common fields:** stable IRI and ID; preferred label; aliases; definition; type; classification rationale; domains; lifecycle; source references; review status; version; `evidenceStatus`; `implementationMaturity`; `learningStatus`.

**Learning fields (all entities):**
- `context` — where this entity applies;
- `forces` — the competing pressures it must balance;
- `whenNotToUse` — contraindications;
- `failureModes` — how it goes wrong in practice;
- `workedExample` and `counterExample`;
- `misconceptions` — common wrong beliefs;
- `distinguishedFrom` — near neighbours with a distinguishing criterion;
- `prerequisites` — concepts to understand first;
- `selfTestQuestion` — one question whose answer demonstrates understanding.

**Type-specific fields:**
- Principle: statement, rationale, patterns/practices it motivates, known tensions with other principles.
- DesignPattern / Architecture (pattern-language form): context, problem, forces, solution, resulting context, consequences, trade-offs, variants, known uses.
- AntiPattern: apparent benefit, actual consequences, symptoms, refactored solution.
- Metric: unit, direction, calculation, measured quality attribute, known pitfalls.
- TestPattern / TestCase: fixture, oracle, assertions, what the test cannot detect.
- Experiment: hypothesis, prediction (author, timestamp, recorded before run), baseline, configuration, results, delta vs prediction, lesson learned.

**Three independent maturity axes:**
- `evidenceStatus`: unsupported, proposed, source-cited, reviewed, replicated, contested.
- `implementationMaturity`: discovered, documented, implemented, tested, benchmarked, production-validated.
- `learningStatus`: read, classified, explained, asserted, predicted, verified.

## 4. Phased roadmap

### Phase 0 — Bootstrap and competency questions
Create repository, dependency lock, CI, architecture decisions and inventory manifest. Define at least 15 competency questions and expected answers for synthetic fixtures. The learner writes their own expected answer for each question before any query exists; both the learner answer and the fixture answer are versioned. Examples: Which patterns address latency? Which alternatives trade accuracy for cost? Which principle motivates permission-aware retrieval? What tests validate ontology inference? Which claims lack evidence? Which patterns are compatible with permission-aware retrieval? Which architecture meets specified constraints? What must I understand before GraphRAG?

Gate: clean checkout runs setup and smoke tests; competency questions and learner answers are versioned.

### Phase 1 — Ontology, shapes and modeling ADRs
Create `ontology/core.ttl`, `ontology/relations.ttl`, `shapes/core.ttl`, `shapes/types.ttl`, `shapes/learning.ttl` and documentation. Reuse standard vocabularies where appropriate. Write ADRs for: classes vs individuals (§3.4); OWL profile and reasoner; classification criteria (§3.2); reasoning scope (§3.4). Create positive and negative fixtures. Validate labels, stable identifiers, required definitions, relationship targets, provenance, type-specific requirements, learning fields and `prerequisiteOf` acyclicity. Do not force every pattern to have an existing executable test.

Gate: ontology parses; reasoner reports consistency; valid fixtures pass SHACL and invalid fixtures fail for expected reasons; the four ADRs are accepted by the learner.

### Phase 2 — Vertical slice (10 concepts, every layer)
Before building breadth, take one coherent thread through a thin version of every later phase (curation, reasoning/queries, retrieval, experiment). Slice concepts:

1. Lexical search
2. BM25
3. Dense retrieval
4. Hybrid search
5. Cross-encoder reranking
6. Accuracy
7. Latency
8. Recall@K
9. P95 latency
10. Measure before optimizing (Principle)

(Accuracy replaced Context ablation testing during implementation: Recall@K must `measure` a quality attribute inside the slice. The slice experiment is itself a component ablation; Context ablation testing remains in the Phase 3 seed.)

Deliverables:
- fully populated entity cards (all learning fields) completed through the learner loop;
- typed edges including at least one `motivates`, one `distinguishedFrom`, one `specializes` and qualified `mayImprove` / `mayDegrade` assertions with conditions;
- SPARQL queries answering the slice competency questions;
- a minimal runnable retrieval experiment on a small public corpus comparing BM25, dense, hybrid and hybrid + reranking on Recall@K and p95 latency, with the learner's hypothesis and prediction recorded before the run;
- a short slice retrospective in `reports/` describing what the learner predicted, what happened and what changed in their understanding.

Gate: all 10 entities reach `learningStatus = verified`; the experiment is reproducible from one command; predictions are timestamped before results; slice competency queries pass.

### Phase 3 — Curated seed graph (40 concepts)
Seed exactly these initial entries (supporting metadata resources are not counted; the 10 slice concepts are included):

Principles
1. Ground before generate
2. Least privilege
3. Bounded autonomy
4. Measure before optimizing

Quality attributes
5. Accuracy
6. Latency
7. Determinism
8. Groundedness
9. Cost efficiency
10. Semantic correctness

Problems and anti-patterns
11. Hallucination
12. Ambiguous business terminology
13. Stale context
14. Context stuffing

Search and retrieval
15. Lexical search
16. Semantic search
17. Hybrid search
18. Dense retrieval
19. BM25
20. Cross-encoder reranking
21. Query rewriting
22. Permission-aware retrieval

Context and LLM
23. Semantic caching
24. Context compression
25. Context provenance
26. Structured output

Architectures and knowledge
27. RAG
28. GraphRAG
29. Semantic layer
30. Knowledge graph
31. OWL
32. SHACL
33. Data contract

Agents and applications
34. Plan and execute
35. Tool routing
36. RAG chatbot

Metrics and tests
37. Recall@K
38. P95 latency
39. Metamorphic testing
40. Context ablation testing

Removed from the earlier draft to make room for principles: HermiT (now a Technology introduced with the reasoner ADR), Data product, Determinism testing (covered by Determinism + Metamorphic testing), Ontology-based inference (covered by the reasoning-scope ADR and OWL). They remain in the expansion inventory.

Classify each entry with written rationale, attach definitions and evidence status, run the learner loop and connect with meaningful typed edges. Each principle must `motivate` at least one seed entry. Avoid arbitrary edge quotas. Provide seed manifest and learner-review queue.

Gate: all 40 entries present, unique and SHACL-valid; no unresolved internal references; borderline classifications (§3.2) have ADRs; reviewed claims distinguishable from proposals; seed competency questions pass; learning-status report generated.

### Phase 4 — Knowledge generation and curation pipeline
Implement source ingestion, extraction into structured candidate records, normalization, entity resolution, duplicate detection, relation proposals, evidence checking, SHACL validation and review/promotion. Use deterministic IDs and idempotent ingestion. Store raw source metadata and extraction configuration. Support incremental updates, rollback, rejected claims and conflicting evidence. Use mock LLM adapters for offline tests; optional real provider via environment variables. The review/promotion step presents each candidate to the learner with its source locator; promotion requires learner action.

Gate: rerunning identical ingestion does not duplicate entities; unsupported citations are rejected or flagged; malformed records quarantined; no unreviewed empirical claim enters trusted graph; no agent-drafted record is promoted without learner action.

### Phase 5 — Reasoning and graph access
Implement SPARQL queries, reasoner adapter, consistency checks and materialization or query-time inference within the scope defined in §3.4. Record reasoner/profile/version. Add query templates for problem-to-pattern, principle-to-pattern, pattern-to-test, alternatives, prerequisites/learning path, distinguish-from, trade-offs and evidence gaps. Test entailment, non-entailment and contradictions. Distinguish unknown from false. Document, with examples, which competency questions are answered by DL entailment and which by SPARQL over qualified assertions.

Gate: competency queries return expected fixture results; known entailments succeed; inconsistent fixtures detected; inferred facts retain derivation metadata.

### Phase 6 — Semantic and agentic discovery
Implement lexical, vector and hybrid retrieval over graph entities; entity linking, query decomposition, graph traversal, context assembly and evidence-aware response generation. Add a simple graph explorer or CLI with neighborhood views, learning-path views, concept cards and source links. Agent tool access is read-only by default, with bounded steps, timeout and token budgets. Compare direct SPARQL, retrieval and agentic discovery.

Gate: runnable examples for each retrieval mode; citations resolve to graph evidence; unknown questions abstain; permission and budget tests pass.

### Phase 7 — Testing and experimentation laboratory
Create machine-readable test registry, fixtures, adapters, evaluation runner and results store. Support exact, semantic, rule, reasoner, execution and human oracles; use LLM judges only as calibrated auxiliary evaluators. Add metamorphic, differential, statistical, adversarial, contract, ablation, performance and regression suites. Measure accuracy, semantic correctness, recall, groundedness, consistency, p50/p95 latency, tokens and cost where applicable. Record model versions, data snapshots, prompts, seeds, repetitions, hardware and uncertainty. Compare LLM-only, RAG, GraphRAG, ontology-guided retrieval and ontology-guided reasoning under matched conditions.

**Predict, then measure.** Every experiment requires a falsifiable `Hypothesis` and a learner `Prediction` (expected direction and rough magnitude, e.g. "hybrid beats BM25 on Recall@10 for queries containing rare identifiers, at < 2× p95 latency") committed before the run. The runner refuses to execute an experiment without a recorded prediction. Results store the delta between prediction and outcome and a one-paragraph lesson.

Gate: automated smoke benchmark produces machine-readable results and report; missing measurements remain null; no fabricated scores; every experiment has a pre-registered prediction; at least one runnable test for each major seed domain where feasible.

### Phase 8 — Controlled expansion
Expand to 100–150 entries, then 250–300, using the inventory below. Add ontology modules only when necessary. Run validation, duplicate checks, regression queries, learner loop and review at each batch. Maintain coverage matrix by domain, entry type (including Principle), evidence status, implementation maturity, learning status and test availability. Track aliases and merges without breaking IDs.

Gate: each batch passes earlier gates; no regression in approved competency questions; coverage gaps documented; every batch introduces principles proportionally, not only patterns and technologies.

### Phase 9 — Full discussion coverage and ongoing research
Ingest every distinct entry from the inventory below and any additional items recovered from the original conversation. Preserve aliases, distinguish overlapping concepts, and document intentional exclusions. Target coverage rather than an arbitrary node count. Generate a final coverage report mapping each original term to canonical IRI or explicit exclusion rationale. Add research gap discovery, comparison reports, export and continuous ingestion workflows. Publish only verified evidence and clearly label proposals.

Gate: 100% of inventory items mapped or explicitly dispositioned; no dangling references; ontology consistency and SHACL checks pass; full regression suite runs; setup and research reports reproducible.

## 5. Primary-source reading list (seed)
Pointers to canonical sources for the seed concepts. These are **leads, not verified citations**: each must be located, read and recorded with a precise source locator before any assertion cites it. "Source needed" means no single canonical source is known; the learner must find and justify one or mark the entity as synthesized.

| Seed concept | Primary-source lead | Status |
|---|---|---|
| Ground before generate | Synthesized principle; support via Lewis et al. 2020 (RAG) and Rashkin et al. 2021 (attribution) | source needed |
| Least privilege | Saltzer & Schroeder 1975, "The Protection of Information in Computer Systems" | to verify |
| Bounded autonomy | — | source needed |
| Measure before optimizing | Knuth 1974, "Structured Programming with go to Statements" | to verify |
| Accuracy, Latency, Cost efficiency | ISO/IEC 25010 product quality model | to verify |
| Determinism | — (LLM non-determinism studies) | source needed |
| Groundedness | Rashkin et al. 2021, "Measuring Attribution in Natural Language Generation Models"; Es et al. 2023, "RAGAS" | to verify |
| Semantic correctness | — | source needed |
| Hallucination | Ji et al. 2023, "Survey of Hallucination in Natural Language Generation" | to verify |
| Ambiguous business terminology | Evans 2003, *Domain-Driven Design* (ubiquitous language, bounded contexts) | to verify |
| Stale context | — | source needed |
| Context stuffing | Liu et al. 2023, "Lost in the Middle: How Language Models Use Long Contexts" | to verify |
| Lexical search, Recall@K | Manning, Raghavan & Schütze 2008, *Introduction to Information Retrieval* | to verify |
| BM25 | Robertson & Zaragoza 2009, "The Probabilistic Relevance Framework: BM25 and Beyond" | to verify |
| Semantic search | Reimers & Gurevych 2019, "Sentence-BERT" | to verify |
| Dense retrieval | Karpukhin et al. 2020, "Dense Passage Retrieval for Open-Domain Question Answering" | to verify |
| Hybrid search | Cormack, Clarke & Büttcher 2009, "Reciprocal Rank Fusion"; Thakur et al. 2021, "BEIR" | to verify |
| Cross-encoder reranking | Nogueira & Cho 2019, "Passage Re-ranking with BERT" | to verify |
| Query rewriting | Ma et al. 2023, "Query Rewriting for Retrieval-Augmented Large Language Models"; Gao et al. 2022, "HyDE" | to verify |
| Permission-aware retrieval | — | source needed |
| Semantic caching | Bang 2023, "GPTCache" | to verify |
| Context compression | Jiang et al. 2023, "LLMLingua"; Xu et al. 2023, "RECOMP" | to verify |
| Context provenance | W3C PROV-O Recommendation (2013) | to verify |
| Structured output | Willard & Louf 2023, "Efficient Guided Generation for Large Language Models" | to verify |
| RAG, RAG chatbot | Lewis et al. 2020, "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" | to verify |
| GraphRAG | Edge et al. 2024, "From Local to Global: A Graph RAG Approach to Query-Focused Summarization" | to verify |
| Semantic layer | Vendor documentation (dbt Semantic Layer, Cube) | to verify |
| Knowledge graph | Hogan et al. 2021, "Knowledge Graphs", ACM Computing Surveys | to verify |
| OWL | W3C OWL 2 Web Ontology Language Document Overview (2012) | to verify |
| SHACL | W3C Shapes Constraint Language Recommendation (2017) | to verify |
| Data contract | Open Data Contract Standard (Bitol) | to verify |
| Plan and execute | Wang et al. 2023, "Plan-and-Solve Prompting"; Yao et al. 2022, "ReAct" | to verify |
| Tool routing | Schick et al. 2023, "Toolformer"; Patil et al. 2023, "Gorilla" | to verify |
| P95 latency | Dean & Barroso 2013, "The Tail at Scale" | to verify |
| Metamorphic testing | Chen, Cheung & Yiu 1998 (technical report); Segura et al. 2016, survey in IEEE TSE | to verify |
| Context ablation testing | — | source needed |

## 6. Full expansion inventory
This is a consolidated seed backlog, not a claim that every item is a formal design pattern. Expand aliases and related concepts during curation.

- Principles: ground before generate, determinism where possible / probabilism where needed, bounded autonomy, least privilege, least context, fail closed, graceful degradation, measure before optimizing, separation of retrieval and generation, single source of truth for semantics, explicit over implicit context, defense in depth, human accountability for consequential decisions, evidence over intuition, simplest sufficient solution, idempotency by design, observability by default, provider independence, reversibility, separation of policy and mechanism.
- Foundations: mathematics, statistics, information theory, entropy, information gain, ML, deep learning, transformers, attention, classification, clustering, optimization, NLP, linguistics, tokenization, NER, parsing, coreference, pragmatics, lexical/distributional/formal/compositional/computational/enterprise/programming-language semantics, description logic, automated reasoning, planning, MDPs, HCI, distributed systems.
- Quality: accuracy, latency, determinism, consistency, reliability, groundedness, relevance, completeness, explainability, traceability, cost efficiency, scalability, freshness, robustness, reproducibility, interoperability, security, controllability, semantic correctness, privacy.
- Search: lexical, semantic, hybrid, neural, federated, agentic, conversational, graph, multimodal, faceted, personalized, ontology-driven, permission-aware search; BM25, HNSW.
- Retrieval: dense, sparse, hybrid, multi-stage, hierarchical, multi-hop, adaptive, iterative, parent-child, metadata-filtered, temporal, cross-domain, diversity-aware, corrective retrieval.
- Query and ranking: intent classification, rewriting, expansion, decomposition, disambiguation, entity linking, semantic query planning, HyDE, routing, clarification, learning to rank, cross-encoder reranking, reciprocal rank fusion, signal/context/freshness/diversity/confidence ranking, business rule boosting.
- RAG: naive, advanced, modular, GraphRAG, agentic, Self-RAG, corrective, adaptive, SQL, multi-source RAG.
- Data and knowledge: canonical vocabulary, entity resolution, semantic mapping, ontology reasoning, ontology-based inference, knowledge graph, data product, metric standardization, semantic contracts, schema grounding, semantic disambiguation, data product discovery, semantic drift, federated semantics, lineage, taxonomy, knowledge extraction/fusion/validation, temporal knowledge, graph embeddings, domain ownership, data contracts, product composition, federated governance, interoperability, schema evolution, quality gates, versioning.
- Ingestion: incremental/real-time indexing, semantic/hierarchical/sliding-window/late chunking, multi-vector indexing, embedding versioning, metadata enrichment, CDC, synchronization, deduplication.
- Semantic technologies: RDF, RDFS, OWL, OWL 2 profiles, SPARQL, SHACL, SKOS, JSON-LD, SWRL, R2RML, PROV-O, HermiT, Pellet, Openllet, ELK, Jena, RDFox; forward/backward chaining, deduction, induction, abduction, classification, consistency checking, materialization, query-time inference, truth maintenance, open/closed world, neuro-symbolic reasoning.
- Context: routing, assembly, ranking, isolation, budgeting, pruning, versioning, provenance, enrichment, progressive retrieval, conflict resolution, permission-aware context.
- LLM: prompt chaining, structured output, model routing/cascading, semantic caching, context compression, reflection, grounding, guardrails, abstention, deterministic hybrid, constrained decoding, fine-tuning.
- Agents: ReAct, plan and execute, orchestrator-worker, supervisor, evaluator-optimizer, human-in-loop, tool routing, handoff, checkpoint/resume, bounded autonomy, parallel execution, consensus; short/long-term, episodic, semantic, procedural and shared memory, consolidation, decay, state persistence; chain/tree/graph of thoughts, self-consistency, symbolic, constraint, causal, temporal, probabilistic, counterfactual, verified and program-aided reasoning.
- Integration: function calling, MCP, A2A, tool discovery/selection/composition/validation/sandboxing, API abstraction, capability negotiation, idempotency; text-to-SQL/SPARQL/Cypher/API/DSL/workflow/GraphQL, semantic parsing, query validation, execution-guided generation.
- Applications: rule-based/LLM/RAG/agentic chatbot, copilot, autonomous agent, AI search, answer engine, recommendation engine, research agent, decision support, knowledge assistant, workflow automation, multi-agent system, conversational analytics; dialogue state, conversation memory, intent, slot filling, context switching, follow-up resolution, grounding, clarification, summarization, escalation, repair, streaming, multimodal and proactive assistance.
- Storage/tools: Qdrant, Milvus, Pinecone, Elasticsearch, OpenSearch, GraphDB, Fuseki, Neo4j, JanusGraph, PostgreSQL, SQL Server, MongoDB, Cube, dbt Semantic Layer, Alation, DataHub, OpenMetadata, Drools, NRules, Feast, Redis, Protégé, RDFLib, pySHACL.
- Performance: prompt/KV caching, continuous batching, speculative decoding, quantization, distillation, early exit, async execution, streaming, dynamic token budgeting.
- Resilience: retry/backoff, circuit breaker, fallback, graceful degradation, timeout, dead letter queue, loop detection, execution budget, checkpoint recovery, compensating transactions, partial results, failure isolation.
- Governance: injection defense, exfiltration prevention, PII redaction, RBAC, ABAC, least privilege, context access, tenant isolation, model governance, audit, residency, policy-as-code, approval gates.
- Observability and lifecycle: distributed tracing, token accounting, cost attribution, context inspection, semantic/model drift, tool monitoring, hallucination monitoring, latency breakdown, decision provenance, LLMOps, AgentOps, prompt/model/ontology/agent versioning, embedding migration, canary, blue-green, registry, experiment tracking, configuration-driven agents, provider independence.
- Feedback: explicit/implicit feedback, active learning, human correction, feedback ranking, prompt optimization, online learning, hard negative mining, failure-driven tests, continuous evaluation.
- Anti-patterns: agent overengineering, context stuffing, infinite loops, blind LLM trust, semantic overengineering, premature vectorization, evaluation by intuition, unbounded tools, silent failure, LLM everywhere, stale context, benchmark overfitting.
- Metrics: precision@K, recall@K, NDCG, MRR, hit rate, context precision/recall, faithfulness, retrieval latency/cost, zero-result rate, cache hit rate, p95 latency, variance, consistency rate, token consumption, duplicate transactions, recovery success.
- Testing: golden datasets, determinism testing, semantic equivalence, metamorphic, property-based, differential, statistical, adversarial, perturbation, ablation, boundary, contract, mutation, counterfactual, combinatorial, invariant, regression, trajectory, tool selection, A/B, shadow, synthetic generation, benchmark-driven development; exact/semantic/rule/reasoner/reference/human/LLM/statistical/constraint/execution oracles.
- Test tools: DeepEval, Ragas, Promptfoo, Giskard, TruLens, LangSmith, Phoenix, Hypothesis, FsCheck, pytest, xUnit, k6, Locust, OWL API.
- Scenarios: inconsistent answers, conflicting data products, incorrect citation, wrong tool, ambiguous business question, retrieval succeeds but generation fails, duplicate transaction, agent failure, embedding upgrade breaks search, terminology change, permissions change mid-run, provider outage, distribution shift, context interference, valid SQL with incorrect business result, hallucinations, slow responses, poor relevance, missing data, high token cost, unauthorized exposure.
- Comparisons: OWL vs SHACL, RDF vs property graph, LLM vs rules, vector vs graph search, RAG vs fine-tuning, agent vs workflow, chatbot vs copilot vs agent, MCP vs A2A, precomputed vs runtime inference, semantic layer vs knowledge graph; accuracy/latency, determinism/creativity, context richness/cost, autonomy/control, freshness/cache, recall/precision, personalization/privacy, flexibility/governance, reasoning depth/time.
- Research: hypothesis-driven and controlled experiments, pre-registered predictions, baselines, ablation, sensitivity, significance, reproducibility, scalability, cost-benefit, Pareto frontier; test cases for repeated revenue queries, paraphrases, OWL subclass entailment, context ablation and idempotent retry.

## 7. Repository layout
```
ai-mkg/
  README.md
  STATUS.md
  docs/adr/
  docs/learning/            # slice retrospective, learning-path notes
  ontology/
  shapes/
  data/{seed,proposed,approved,inferred}/
  inventory/
  sources/                  # reading list, verified source locators
  queries/
  src/{ingestion,curation,reasoning,retrieval,agents,evaluation}/
  tests/{unit,shapes,reasoning,integration,regression,security}/
  experiments/{configs,fixtures,predictions,results}/
  reports/
  ui/
```

## 8. Definition of done
A new developer can clone, validate, query, extend and benchmark the graph using documented commands. All entries have canonical identifiers and provenance; empirical claims are qualified; full inventory coverage is auditable; results are reproducible. Track evidence maturity, implementation maturity and learning status as three independent axes (§3.5). A passing shape or reasoner check never substitutes for experimental evidence.

Learning done: every seed entity has reached `learningStatus = verified`; for each seed entity the learner can, without the graph open, state its forces, one contraindication, one near-neighbour it is distinguished from, and the principle that motivates it; every experiment has a recorded prediction, outcome and lesson.

## 9. Decisions and limitations
The stack, the 10-concept vertical slice, the 40-entry seed and phase gates are proposed defaults, not user-mandated choices. This is an implementation specification, not an implemented or externally validated system. The inventory consolidates the discussion and should be reconciled against the original conversation before declaring full coverage. The reading list in §5 contains unverified leads; external source verification and actual benchmarks remain future implementation work.
