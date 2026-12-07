# STATUS

## Phase 0 — Bootstrap and competency questions
- [x] Repository, `uv.lock` (releases ≥7 days old)
- [x] ADR process (`docs/adr/0001`, status Proposed — learner to accept)
- [x] Inventory manifest generated from spec §6 (`inventory/inventory.csv`, 477 terms, all pending)
- [x] 18 competency questions with SPARQL and synthetic fixture answers; fixture tests pass
- [ ] **Learner:** write `learner_answer` for each CQ in `competency/questions.yaml` before running `aimkg cq`

Gate: setup + smoke tests pass on clean checkout ✅ · CQs versioned ✅ · learner answers versioned ⏳

## Phase 1 — Ontology, shapes and modeling ADRs
- [x] `ontology/core.ttl` (meta-classes, disjointness, contract properties), `ontology/relations.ttl` (OWL 2 RL)
- [x] `shapes/core.ttl`, `shapes/types.ttl`, `shapes/learning.ttl` (incl. prerequisite acyclicity, no direct empirical triples)
- [x] Reasoner adapter (`owlrl`, OWL 2 RL) with consistency checking — `uv run aimkg reason`
- [x] SHACL validation wrapper — `uv run aimkg validate`
- [x] Positive SHACL fixture + 17 negative mutation fixtures, each failing only on its expected focus/reason
- [x] Reasoning fixtures: 7 entailments, 4 non-entailments, 3 inconsistent fixtures detected
- [ ] **Learner:** review and accept/amend ADRs 0001–0005 (`docs/adr/`), answering the questions at the end of each

Gate: ontology parses ✅ · reasoner reports consistency ✅ · valid fixtures pass / invalid fail for expected reasons ✅ · ADRs accepted ⏳

## Phase 2 — Vertical slice
- [x] 10 slice cards drafted with all learning fields (`data/seed/cards/`), SHACL-valid, consistent
      (lexical-search, bm25, dense-retrieval, hybrid-search, cross-encoder-reranking, accuracy, latency, recall-at-k,
      p95-latency, measure-before-optimizing). Accuracy replaced context-ablation-testing in the slice (spec updated).
- [x] Typed edges incl. `motivates`, `distinguished_from`, `implements`, `requires`; 9 qualified assertions with conditions
- [x] Slice CQs (CQ01, CQ08, CQ09, CQ10, CQ13, CQ17) pass against the seed graph — `uv run aimkg cq --check`
- [x] Retrieval implementations: BM25, dense (MiniLM bi-encoder), hybrid RRF, cross-encoder reranking (`src/aimkg/retrieval/`)
- [x] Experiment runner with pre-registration guard, bootstrap CIs, provenance (`aimkg experiment run slice-retrieval`)
- [x] Smoke run (synthetic) works; real models and SciFact download verified (SciFact sha256 pinned) without computing SciFact metrics
- [ ] **Learner:** run the learner loop on the 10 slice cards (read sources → classify → explain → assert)
- [ ] **Learner:** review hypotheses H1–H7, fill and commit `experiments/predictions/slice-retrieval.yaml`, then run the experiment
- [ ] **Learner:** write `docs/learning/slice-retrospective.md`

Gate: 10 entities at `learningStatus = verified` ⏳ · experiment reproducible from one command ✅ (blocked on predictions by design) ·
predictions timestamped before results ⏳ · slice CQs pass ✅

## Phase 3 — Curated seed graph (40 concepts)
- [x] 40 seed cards (`data/seed/cards/`), matching `inventory/seed-manifest.yaml` (ids, types, slice and borderline flags)
- [x] SHACL: 0 violations; 12 warnings (entities without a `distinguished_from` entry — prompts for you, not errors)
- [x] OWL 2 RL consistent; inverse entailments verified on the seed (e.g. least-privilege realizedBy permission-aware-retrieval)
- [x] 26 qualified assertions with named conditions; all `proposed`; every cited source is a `lead` → approved graph holds no claims yet
- [x] 13 seed CQs with recorded expectations pass; 5 progress-dashboard CQs (CQ04, CQ12, CQ15, CQ16, CQ18) intentionally open
- [x] Borderline classifications (8) documented in ADR 0004 for your decision
- [x] Inventory: 39/477 terms mapped (auto + `inventory/dispositions.yaml`), 438 pending for Phases 8–9
- [x] Review queue `uv run aimkg review [--write]`, gate report `uv run aimkg gates`
- [ ] **Learner:** review queue — approve/rewrite cards, verify sources, approve or re-condition assertions

Gate: 40 entries present, unique, SHACL-valid ✅ · no unresolved references ✅ · reviewed vs proposed distinguishable ✅ ·
seed CQs pass ✅ · learner review ⏳

## Current gate summary (`uv run aimkg gates`)
10 pass · 0 fail · 7 waiting on the learner.

## Open items / blockers
- Spec §4 Phase 2 slice changed: Accuracy replaced Context ablation testing (Recall@K must measure an in-slice quality attribute).

## Next steps (in order)
1. Write `learner_answer` for the 18 CQs, then `uv run aimkg cq` and fill `learner_reflection`.
2. Accept or amend ADRs 0001–0005.
3. Slice learner loop on the 10 slice cards; verify their sources in `sources/sources.yaml`.
4. Fill and commit `experiments/predictions/slice-retrieval.yaml`; run `uv run aimkg experiment run slice-retrieval`.
5. Write `docs/learning/slice-retrospective.md`; approve/re-condition slice assertions based on results.

## Phase 4 — Knowledge generation and curation pipeline
- [x] LLM adapter (`src/aimkg/llm.py`): LLM Gateway via OAuth client-credentials, OpenAI-compatible
      chat completions, system trust store for TLS, content-addressed response cache, deterministic `MockLLM`
- [x] Pipeline (`src/aimkg/curation/`): raw sources → chunk → LLM extraction → normalization → entity resolution
      (exact + fuzzy duplicate flags) → card drafting → evidence check (verbatim quotes) → SHACL → staging
- [x] Deterministic run ids, ingest ledger (incremental), run manifests (config, model, prompt hash, source sha256)
- [x] Rejected claims (unsupported citations, wrong object types), conflict flags vs existing assertions, quarantine
      (malformed JSON, unknown meta-classes, SHACL-failing drafts)
- [x] Learner-only promotion (`aimkg promote <run> --by <you>`), rollback (`aimkg ingest rollback <run>`), lossless YAML round-trip
- [x] Gate tests (`tests/curation/`): idempotent re-run, unsupported citations rejected, malformed quarantined,
      promoted records never in the trusted graph, rollback byte-identical
- [ ] **Learner:** put LLM credentials in `.env` (see `.env.example`), then `uv run aimkg llm ping`

Gate: no duplicate entities on re-run ✅ · unsupported citations rejected ✅ · malformed quarantined ✅ · no unreviewed claim trusted ✅

## Phase 5 — Reasoning and graph access
- [x] Query templates (`queries/templates.yaml`): problem-to-pattern, principle-to-pattern, pattern-to-test, alternatives,
      prerequisites, distinguish, trade-offs, evidence gaps, contradictions, neighbourhood — `uv run aimkg query list`
- [x] Materialized inference (`uv run aimkg materialize`): named graphs per rule (OWL 2 RL closure, SPARQL rules in
      `queries/rules/`), `inferred/meta` with reasoner/profile/version/input hash/time and per-triple derivations
- [x] Contradiction detection: same-condition opposite claims flagged `potentiallyContradicts`; different-condition
      pairs reported as a trade-off map (e.g. dense retrieval in-domain vs out-of-domain)
- [x] Three-valued answers (`uv run aimkg ask rag type Principle` → false via disjointness; unstated → unknown) and
      applicability (`--condition`) → applicable / contraindicated / unknown
- Fuseki is not required: rdflib executes all templates; the TriG output loads into Fuseki/GraphDB unchanged.

Gate: competency queries ✅ · known entailments ✅ · inconsistent fixtures detected ✅ · derivation metadata ✅

## Phase 6 — Semantic and agentic discovery
- [x] Entity retrieval over cards: lexical (BM25), vector (hashing encoder offline; `AIMKG_ENCODER=minilm` for MiniLM), hybrid (RRF)
- [x] Entity linking (longest label/alias match, retrieval fallback), intent routing to query templates (SPARQL mode)
- [x] Context assembly with provenance and review status (entity cards, claims with conditions + evidence state,
      distinctions, typed relations, neighbours) under a token budget
- [x] Evidence-aware answers: cite `[E#]`, invalid citations detected, abstention (relevance gate + `INSUFFICIENT CONTEXT`),
      prompt-injection guard (instruction-like sentences dropped and traced)
- [x] Bounded read-only agent: 4 read-only tools, step/timeout/token budgets, denied tools traced, no writes (tested)
- [x] Layer permissions: `--layer approved` sees only human-approved knowledge
- [x] Mode comparison on `experiments/fixtures/golden/discovery.yaml` (20 questions; agent-drafted, review it)
      — `uv run aimkg discover-compare --llm remote`
- Examples: `uv run aimkg discover "What are the trade-offs of hybrid search?" --mode sparql|graph|retrieval|agent`

Gate: runnable example per mode ✅ · citations resolve ✅ · unknown questions abstain ✅ · permission + budget tests ✅

## Phase 7 — Testing and experimentation laboratory
- [x] Machine-readable test registry (`experiments/registry.yaml`, 14 suites) linked to graph entities and domains
- [x] Oracles: exact, semantic, rule, reasoner, execution, human (pending), LLM judge (auxiliary; ignored until
      calibrated against ≥10 human labels at ≥0.8 agreement — `experiments/fixtures/judge-calibration.yaml`)
- [x] Suites: regression (CQs, entailments, entity Recall@5), contract (answers, SHACL), metamorphic (paraphrase,
      irrelevant entity), differential (SPARQL vs GraphRAG), statistical (determinism + bootstrap CI), adversarial
      (abstention, injection, prompt leakage), ablation (leave-one-out context), performance (p50/p95 per mode), slice smoke
- [x] Runner + results store (`uv run aimkg lab run [--llm remote]` → `experiments/results/lab/`, `reports/lab-*.md`),
      environment/model/seed/repetitions recorded, missing measurements stay null, per-domain coverage
- [x] Pre-registered architecture comparison (`experiments/configs/architecture-comparison.yaml`): LLM-only, RAG,
      GraphRAG, ontology-guided retrieval, ontology-guided reasoning on the same golden set; refuses without your predictions
- Current mock smoke: 12 pass, 1 fail (metamorphic-paraphrase: the mock answerer drifts on paraphrases — expected
  for the mock; rerun with `--llm remote`), 1 pending (judge calibration). Uncovered seed domains: applications,
  integration, observability, research.
- [ ] **Learner:** fill and commit `experiments/predictions/architecture-comparison.yaml`; label judge-calibration items

Gate: smoke benchmark machine-readable ✅ · nulls preserved ✅ · no fabricated scores ✅ · ≥1 suite per major domain (13/17) ✅

## Phase 8 — Controlled expansion
- [x] Expansion batches (`uv run aimkg expand propose --count 70 [--section ...] [--llm remote]`): LLM triage of pending
      inventory terms (new / alias / exclude), drafting of new cards without citations (`evidence_status: unsupported`),
      duplicate detection, SHACL quarantine, staging under `data/staging/batch-*`; promotion also applies dispositions
- [x] `aimkg expand check`: SHACL, consistency, seed-CQ regression, duplicate labels across the curated set
- [x] ID-preserving merges (`aimkg merge <old> <new> --by <you>`) via `data/seed/redirects.yaml` (old IRI stays,
      `owl:deprecated` + `dcterms:isReplacedBy`; references resolved at compile time; redirected ids cannot be reused)
- [x] Coverage matrix (`uv run aimkg coverage` → `reports/coverage.md|csv`): domain × type, evidence, implementation,
      learning, review status, test availability (runnable / documented / none)
- [x] First real LLM batch `batch-47b18c3163` (gpt-oss-120b via gateway): 70 terms triaged → 69 SHACL-valid drafts
      staged (15 Principle, 14 QualityAttribute, 10 AntiPattern, 27 Technique, 2 Architecture, 1 Algorithm), 1 alias,
      0 quarantined. Review `data/staging/batch-47b18c3163/report.md`; note the alias of "determinism where possible /
      probabilism where needed" → `determinism` (a principle mapped to a quality attribute — likely reject).
      Promote with `uv run aimkg promote batch-47b18c3163 --by <you>` (cards stay `proposed`; 40 → 109 entries).
- [ ] **Learner:** review and promote batches until 100–150, then 250–300 entries

## Phase 9 — Full coverage and ongoing research
- [x] `aimkg research inventory` → `reports/inventory-coverage.md`: every §6 term → canonical IRI or disposition
- [x] Triage-only passes (`aimkg expand propose --triage-only`) to disposition terms cheaply (aliases, exclusions)
- [x] `aimkg research gaps` → `reports/research-gaps.md` (unverified claims/sources, QAs without metrics, untested
      patterns, opposite-effect pairs, contested claims, unanswered CQs, unlearned entities, least-covered sections)
- [x] Comparison reports (`aimkg research comparisons`, `aimkg research compare <a> <b>`) for inventory "X vs Y" items
- [x] Exports (`aimkg export --format ttl|jsonld|trig|nt|csv [--trusted]`); proposals labelled; `--trusted` = approved only
- [x] Scheduled ingestion CI job (`ingest:scheduled`): stages proposals as artifacts, never promotes (not yet run on a runner)
- Inventory: 39/477 terms mapped (8.2%); Phase 9 gate needs 100% mapped or excluded

## Workbench UI
- [x] Streamlit app (`uv run streamlit run ui/app.py --server.address localhost`): Overview/gates, Explorer (cards,
      neighbourhood graph, learning + review actions), Ask (5 modes, mode comparison), Competency questions (answer
      first), Review (claims, source verification, ADR acceptance), Reasoning (true/false/unknown, templates), Lab
      (suites, prediction forms, smoke/real runs), Curation (raw sources, runs, promote/rollback), Expansion (batches,
      coverage, inventory)
- [x] All learner-owned writes require your name (never `agent`); headless AppTest smoke tests for every page

## Current gate summary (`uv run aimkg gates`)
15 pass · 0 fail · 11 waiting on the learner (answers, ADRs, reviews, predictions, `.env`, expansion review).

## Open items
- Batch fixes found by the real run: tolerant term matching, distinction de-duplication, reference pruning instead of
  cascading quarantine, prerequisite-cycle breaking, unicode-dash slugs (`learning-to-rank`).
- Gateway client uses standard `httpx` OAuth client-credentials call (`src/aimkg/llm.py`);
  no proprietary auth SDK is required.
