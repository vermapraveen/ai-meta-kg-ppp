# Ingestion run batch-47b18c3163

Model `openai/gpt-oss-120b`, prompts `e9ea91a70af5f0df`.

| staged cards | assertions on existing | rejected | quarantined | mentions of existing |
|---|---|---|---|---|
| 69 | 0 | 0 | 0 | 0 |

## Staged cards

- `adaptive-retrieval` (Technique) - inventory term: Retrieval::adaptive; pruned references: addresses -> hybrid-search
- `advanced-rag` (Technique) - inventory term: RAG::advanced; dropped unresolved references: alternative_to -> naïve-rag, distinction naïve-rag; pruned references: addresses -> ground-before-generate, addresses -> groundedness
- `agent-overengineering` (AntiPattern) - inventory term: Anti-patterns::agent overengineering; pruned references: addresses -> reliability
- `agentic-rag` (Architecture) - inventory term: RAG::agentic; dropped unresolved references: prerequisite agents
- `benchmark-overfitting` (AntiPattern) - inventory term: Anti-patterns::benchmark overfitting; pruned references: addresses -> accuracy
- `blind-llm-trust` (AntiPattern) - inventory term: Anti-patterns::blind LLM trust
- `business-rule-boosting` (Technique) - inventory term: Query and ranking::business rule boosting
- `clarification` (Technique) - inventory term: Query and ranking::clarification; dropped unresolved references: motivates -> user-centric design
- `completeness` (QualityAttribute) - inventory term: Quality::completeness; pruned references: addresses -> relevance, motivates -> context-provenance
- `consistency` (QualityAttribute) - inventory term: Quality::consistency; pruned references: addresses -> reproducibility
- `controllability` (QualityAttribute) - inventory term: Quality::controllability; pruned references: addresses -> reliability
- `corrective-retrieval` (Technique) - inventory term: Retrieval::corrective retrieval; pruned references: addresses -> accuracy, addresses -> relevance
- `cross-domain-retrieval` (Technique) - inventory term: Retrieval::cross-domain; pruned references: addresses -> semantic-search
- `defense-in-depth` (Principle) - inventory term: Principles::defense in depth
- `diversity-aware-retrieval` (Technique) - inventory term: Retrieval::diversity-aware; pruned references: addresses -> relevance
- `entity-linking-for-query-and-ranking` (Technique) - inventory term: Query and ranking::entity linking; dropped unresolved references: distinction query expansion; pruned references: addresses -> relevance
- `evaluation-by-intuition` (AntiPattern) - inventory term: Anti-patterns::evaluation by intuition
- `evidence-over-intuition` (Principle) - inventory term: Principles::evidence over intuition
- `explainability` (QualityAttribute) - inventory term: Quality::explainability; pruned references: addresses -> groundedness, motivates -> human-accountability-for-consequential-decisions
- `explicit-over-implicit-context` (Principle) - inventory term: Principles::explicit over implicit context
- `fail-closed` (Principle) - inventory term: Principles::fail closed
- `freshness` (QualityAttribute) - inventory term: Quality::freshness; pruned references: addresses -> temporal-retrieval
- `graceful-degradation` (Principle) - inventory term: Principles::graceful degradation; pruned references: addresses -> silent-failure
- `hierarchical-retrieval` (Technique) - inventory term: Retrieval::hierarchical; pruned references: addresses -> accuracy, addresses -> recall-at-k
- `human-accountability-for-consequential-decisions` (Principle) - inventory term: Principles::human accountability for consequential decisions
- `hyde-hypothetical-document-embedding` (Technique) - inventory term: Query and ranking::HyDE; dropped unresolved references: alternative_to -> naïve rag, distinction naïve rag; pruned references: addresses -> groundedness, motivates -> ground-before-generate
- `idempotency-by-design` (Principle) - inventory term: Principles::idempotency by design; pruned references: addresses -> infinite-loops
- `infinite-loops` (AntiPattern) - inventory term: Anti-patterns::infinite loops; pruned references: addresses -> silent-failure
- `intent-classification-for-query-and-ranking` (Technique) - inventory term: Query and ranking::intent classification; pruned references: addresses -> relevance
- `interoperability` (QualityAttribute) - inventory term: Quality::interoperability; dropped unresolved references: addresses -> vocabulary-mismatch, addresses -> shared-business-vocabulary-absent, relation contrindicated_when
- `iterative-retrieval` (Technique) - inventory term: Retrieval::iterative
- `learning-to-rank` (Technique) - inventory term: Query and ranking::learning to rank; pruned references: addresses -> relevance
- `least-context` (Principle) - inventory term: Principles::least context
- `llm-everywhere` (AntiPattern) - inventory term: Anti-patterns::LLM everywhere
- `metadata-filtered-retrieval` (Technique) - inventory term: Retrieval::metadata-filtered; pruned references: motivates -> privacy
- `modular-rag` (Architecture) - inventory term: RAG::modular; dropped unresolved references: addresses -> naïve-rag, alternative_to -> naïve-rag, distinction naïve-rag
- `multi-hop-retrieval` (Technique) - inventory term: Retrieval::multi-hop
- `multi-signal-contextual-ranking` (Technique) - inventory term: Query and ranking::signal/context/freshness/diversity/confidence ranking; pruned references: addresses -> relevance
- `multi-stage-retrieval` (Technique) - inventory term: Retrieval::multi-stage; dropped unresolved references: conflicts_with -> strict-latency-budget
- `naive-rag` (Technique) - inventory term: RAG::naive
- `observability-by-default` (Principle) - inventory term: Principles::observability by default
- `parent-child-retrieval` (Technique) - inventory term: Retrieval::parent-child; pruned references: addresses -> hierarchical-retrieval
- `premature-vectorization` (AntiPattern) - inventory term: Anti-patterns::premature vectorization; pruned references: addresses -> robustness
- `privacy` (QualityAttribute) - inventory term: Quality::privacy; pruned references: addresses -> security
- `provider-independence` (Principle) - inventory term: Principles::provider independence; dropped prerequisite interoperability (would create a cycle)
- `query-decomposition` (Technique) - inventory term: Query and ranking::decomposition; pruned references: addresses -> query-disambiguation
- `query-disambiguation` (Technique) - inventory term: Query and ranking::disambiguation; dropped prerequisite entity-linking-for-query-and-ranking (would create a cycle); dropped prerequisite intent-classification-for-query-and-ranking (would create a cycle)
- `query-expansion` (Technique) - inventory term: Query and ranking::expansion; dropped unresolved references: relation implemented_by; pruned references: addresses -> bm25, addresses -> dense-retrieval, addresses -> semantic-search
- `query-routing` (Technique) - inventory term: Query and ranking::routing
- `reciprocal-rank-fusion` (Algorithm) - inventory term: Query and ranking::reciprocal rank fusion; pruned references: addresses -> accuracy, addresses -> relevance
- `relevance` (QualityAttribute) - inventory term: Quality::relevance
- `reliability` (QualityAttribute) - inventory term: Quality::reliability; pruned references: addresses -> robustness, measures -> p95-latency; dropped prerequisite observability-by-default (would create a cycle)
- `reproducibility` (QualityAttribute) - inventory term: Quality::reproducibility; pruned references: addresses -> consistency; dropped prerequisite idempotency-by-design (would create a cycle)
- `reversibility` (Principle) - inventory term: Principles::reversibility; dropped unresolved references: relation contrindicated_when; pruned references: addresses -> reliability
- `robustness` (QualityAttribute) - inventory term: Quality::robustness; pruned references: addresses -> silent-failure, motivates -> defense-in-depth, motivates -> graceful-degradation; dropped prerequisite graceful-degradation (would create a cycle)
- `scalability` (QualityAttribute) - inventory term: Quality::scalability; pruned references: addresses -> cost-efficiency, addresses -> latency
- `security` (QualityAttribute) - inventory term: Quality::security; pruned references: addresses -> defense-in-depth, addresses -> fail-closed, addresses -> least-privilege; dropped prerequisite privacy (would create a cycle)
- `self-rag` (Technique) - inventory term: RAG::Self-RAG; dropped unresolved references: alternative_to -> naïve-rag, conflicts_with -> external-retrieval-service, distinction naïve-rag
- `semantic-overengineering` (AntiPattern) - inventory term: Anti-patterns::semantic overengineering
- `semantic-query-planning` (Technique) - inventory term: Query and ranking::semantic query planning
- `separation-of-policy-and-mechanism` (Principle) - inventory term: Principles::separation of policy and mechanism; dropped prerequisite security (would create a cycle)
- `separation-of-retrieval-and-generation` (Principle) - inventory term: Principles::separation of retrieval and generation
- `silent-failure` (AntiPattern) - inventory term: Anti-patterns::silent failure; pruned references: addresses -> observability-by-default
- `simplest-sufficient-solution` (Principle) - inventory term: Principles::simplest sufficient solution; pruned references: addresses -> latency
- `single-source-of-truth-for-semantics` (Principle) - inventory term: Principles::single source of truth for semantics
- `sparse-retrieval` (Technique) - inventory term: Retrieval::sparse; pruned references: addresses -> bm25
- `temporal-retrieval` (Technique) - inventory term: Retrieval::temporal; pruned references: addresses -> freshness
- `traceability` (QualityAttribute) - inventory term: Quality::traceability; pruned references: addresses -> reliability; dropped prerequisite observability-by-default (would create a cycle)
- `unbounded-tools` (AntiPattern) - inventory term: Anti-patterns::unbounded tools; pruned references: addresses -> cost-efficiency, addresses -> reliability, validated_by -> observability-by-default

## Rejected


## Quarantined


Nothing here is trusted: promotion adds cards as `proposed`; approval is a separate learner step.
