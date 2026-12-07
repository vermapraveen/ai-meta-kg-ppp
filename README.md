# AI-MKG: An Evidence-Aware Semantic Knowledge Graph for AI Engineering

An extensible, evidence-aware knowledge graph and evaluation laboratory that formalizes AI engineering principles, design patterns, failure modes, and metrics using Semantic Web standards (OWL 2 RL, SHACL, PROV-O). Designed for researchers, system architects, and practitioners evaluating retrieval-augmented generation and context engineering architectures.

## Motivation and Research Questions

AI engineering literature is largely fragmented across blog posts, framework documentation, and empirical papers with non-standardized terminology. Developers frequently conflate distinct abstractions (such as semantic search versus dense retrieval, or design principles versus concrete architectures) and lack systematic mechanisms to trace claimed performance improvements back to verifiable empirical evidence.

This project investigates three primary research questions:
1. Formalization: Can a machine-readable pattern language based on description logic (OWL 2 RL) and closed-world shapes (SHACL) detect architectural anti-patterns, trade-offs, and circular dependencies in AI system designs?
2. Evidence Reification: How can empirical assertions regarding AI quality attributes (e.g., latency, recall, hallucination) be conditioned on operating environments and audited for provenance without generating false logical entailments?
3. Pre-registered Evaluation: Can automated test harnesses enforce pre-registered experimental hypotheses and confidence intervals before executing retrieval and reasoning comparisons, eliminating evaluation-by-intuition?

## Key Features

| Capability | Status tag | Where (file path) |
|---|---|---|
| Core Meta-Ontology (OWL 2 RL) | Implemented | `ontology/core.ttl`, `ontology/relations.ttl` |
| Structural and Contract Validation | Implemented | `shapes/core.ttl`, `shapes/types.ttl`, `shapes/learning.ttl`, `src/aimkg/validate.py` |
| Curated Seed Knowledge Base (40 entities) | Implemented | `data/seed/cards/*.yaml`, `data/seed/vocabulary.yaml` |
| Bidirectional Named Graphs (Proposed vs Approved) | Implemented | `src/aimkg/compile.py`, `data/proposed/`, `data/approved/` |
| Deductive Closure and Consistency Checking | Implemented | `src/aimkg/reasoning.py` |
| Competency Query Suite (18 CQ queries) | Implemented | `competency/questions.yaml`, `queries/cq/` |
| Parameterized Query Templates and Rule Inference | Implemented | `queries/templates.yaml`, `queries/rules/`, `src/aimkg/access.py` |
| Materialized Inferences with Derivation Provenance | Implemented | `src/aimkg/access.py`, `data/inferred/` |
| Tri-State Truth and Applicability Evaluation | Implemented | `src/aimkg/access.py` |
| Multi-Stage Retrieval (BM25, Dense, RRF, Cross-Encoder) | Implemented | `src/aimkg/retrieval/*.py` |
| Discovery Engine (SPARQL, Retrieval, Graph-RAG, Agent) | Implemented | `src/aimkg/discovery/engine.py`, `src/aimkg/discovery/agent.py` |
| Automated Ingestion and Curation Pipeline | Implemented | `src/aimkg/curation/pipeline.py` |
| Identifier Preservation and Redirects on Merge | Implemented | `data/seed/redirects.yaml`, `src/aimkg/curation/merge.py` |
| Test Laboratory (14 Suites across 8 Test Types) | Implemented | `experiments/registry.yaml`, `src/aimkg/lab/suites.py` |
| Pre-registration Verification Harness | Implemented | `src/aimkg/evaluation/experiment.py`, `src/aimkg/lab/runner.py` |
| Streamlit Workbench UI | Implemented | `ui/app.py`, `src/aimkg/ui/pages.py` |
| Coverage Matrix and Inventory Audit Engine | Implemented | `src/aimkg/coverage.py`, `inventory/inventory.csv` |
| SciFact Retrieval Benchmark Execution | Proof of concept | `experiments/configs/slice-retrieval.yaml` |
| Five-Arm Architecture Comparison Benchmark | Proof of concept | `experiments/configs/architecture-comparison.yaml` |
| Auxiliary LLM Judge Calibration | Proof of concept | `experiments/fixtures/judge-calibration.yaml`, `src/aimkg/lab/oracles.py` |
| Full 477-Term Inventory Expansion | Partial | `inventory/inventory.csv`, `data/staging/` |
| Scheduled Ingestion CI Workflow | Proof of concept | `.gitlab-ci.yml` |

## Architecture

The system decouples authored human knowledge from compiled RDF graphs and derived execution spaces:
1. Authoring Layer: Entity cards are authored as structured YAML defining contextual forces, trade-offs, failure modes, near-neighbor distinctions, and empirical assertions.
2. Compilation and Validation: `src/aimkg/compile.py` transforms YAML cards into RDF triples, separating unreviewed submissions into `data/proposed/` while admitting only human-verified assertions backed by primary sources into `data/approved/`. pySHACL validates structural integrity without inference.
3. Logical Inference: An OWL 2 RL deductive closure (`src/aimkg/reasoning.py`) resolves property hierarchies, symmetric properties, and disjointness violations. SPARQL CONSTRUCT rules derive secondary relationships while logging derivation metadata into `data/inferred/`.
4. Discovery and Evaluation: A unified interface queries the graph via direct SPARQL routing, lexical-dense hybrid retrieval, neighbourhood graph traversal, or a bounded read-only agent.

```mermaid
flowchart TD
    subgraph Authoring ["1. Authoring Layer"]
        Cards["YAML Entity Cards\n(data/seed/cards/)"]
        Sources["Source Registry\n(sources/sources.yaml)"]
        Conds["Applicability Conditions\n(data/seed/conditions.yaml)"]
    end

    subgraph BuildEngine ["2. Compilation & Validation"]
        Compiler["Card Compiler\n(src/aimkg/compile.py)"]
        SHACL["SHACL Validator\n(shapes/*.ttl)"]
        Proposed["Proposed Graph\n(data/proposed/graph.ttl)"]
        Approved["Approved Graph\n(data/approved/graph.ttl)"]
    end

    subgraph Reasoning ["3. Reasoning & Inference"]
        OWL["OWL 2 RL Reasoner\n(owlrl)"]
        Rules["SPARQL Rules\n(queries/rules/)"]
        Inferred["Inferred Named Graphs\n(data/inferred/)"]
    end

    subgraph AccessDiscovery ["4. Discovery & Access"]
        DirectSPARQL["SPARQL Templates\n(queries/templates/)"]
        Retriever["Hybrid Retrieval\n(BM25 + Dense + RRF)"]
        GraphRAG["Graph-RAG Traversal\n(Context Assembly)"]
        Agent["Bounded Read-Only Agent\n(Tools & Budget)"]
    end

    subgraph Lab ["5. Evaluation Laboratory"]
        Registry["Test Registry\n(14 Suites)"]
        Prereg["Pre-registration Guard\n(Git Commit Check)"]
        Runner["Lab Runner\n(Bootstrap CI)"]
    end

    Cards --> Compiler
    Sources --> Compiler
    Conds --> Compiler
    Compiler --> Proposed
    Compiler --> Approved
    Proposed --> SHACL
    Proposed --> OWL
    OWL --> Rules
    Rules --> Inferred

    Proposed --> DirectSPARQL
    Proposed --> Retriever
    Inferred --> GraphRAG
    DirectSPARQL --> Agent
    Retriever --> Agent

    DirectSPARQL --> Registry
    GraphRAG --> Registry
    Registry --> Prereg
    Prereg --> Runner
```

## Methodology

### Schema and Logical Integrity
- Ontology Profile: Restricted to OWL 2 RL, ensuring polynomial-time deductive closure via forward-chaining rule execution (`owlrl`).
- Metaclass Partitioning: `owl:AllDisjointClasses` enforces that entities belong to exactly one primary meta-class (e.g., `Principle`, `DesignPattern`, `QualityAttribute`, `Problem`). Cross-classification raises logical contradictions during consistency checking.
- Closed-World Structural Gates: Structural validity is evaluated using W3C SHACL without prior inference, ensuring schema violations are detected rather than obscured by domain/range entailment.
- Directed Acyclicity: Prerequisite chains (`mkg:prerequisiteOf`) are validated for strict acyclicity using SHACL SPARQL targets.

### Evidence Reification and Three-Valued Logic
- Qualified Assertions: Empirical relationships (`mayImprove`, `mayDegrade`, `mayCause`) are never asserted as direct binary triples. They are reified as `mkg:Assertion` resources containing applicability conditions, target metrics, review status, and located citations.
- Open-World Semantic Guarantees: Query results distinguish between `true` (asserted or entailed), `false` (negation proved through disjointness or negative property assertions), and `unknown` (unrecorded in the open world). Absence of an edge is never equated with falsity.

### Reproducibility and Statistical Rigor
- Deterministic Pipelines: Raw source extraction, term triage, and candidate generation record SHA-256 source digests, model names, and prompt hashes.
- Pre-registered Experiments: Benchmark runners check that hypotheses, directions (`>`, `<`, `=`), and numerical interval bounds `[min, max]` are committed to Git before executing non-synthetic runs.
- Estimation: Metrics report 95% bootstrap confidence intervals (1,000 resamples) alongside point estimates. Missing measurements remain `null` and are never imputed.

## Results So Far

The project maintains committed structural measurements and pipeline verification runs. No production benchmark scores are reported yet, as real-corpus evaluation awaits human pre-registration commits.

| Metric / Artifact | Value | Source File | Caveats |
|---|---|---|---|
| Automated Test Pass Count | 179 passed, 2 deselected | `tests/` | Evaluated locally under Python 3.12 (`uv run pytest`) |
| Seed Graph Entity Count | 40 entities | `inventory/seed-manifest.yaml` | Hand-curated initial seed set |
| Proposed Graph Size | 2,340 triples | `data/proposed/graph.ttl` | Includes draft cards and empirical assertions |
| Approved Graph Size | 168 triples | `data/approved/graph.ttl` | Contains only verified vocabulary and human-reviewed nodes |
| Seed Assertions | 26 assertions | `data/seed/cards/*.yaml` | All currently in `proposed` review status |
| Test Suite Registry Coverage | 13 of 17 seed domains | `experiments/registry.yaml` | Applications, integration, observability, research lack dedicated suites |
| Inventory Backlog Coverage | 39 mapped / 477 total (8.2%) | `inventory/inventory.csv` | Full inventory disposition in progress |
| Staged Expansion Candidates | 69 candidate cards | `data/staging/batch-47b18c3163/` | Machine-generated drafts awaiting human promotion |
| Pinned Benchmark Checksum | SciFact dataset verified | `experiments/fixtures/datasets.lock.yaml` | SHA-256: `536e14446a0ba56ed1398ab1055f39fe852686ecad24a6306c80c490fa8e0165` |
| Real Benchmark Evaluation Scores | None committed | `experiments/results/` | Real SciFact and 5-arm comparison runs intentionally blocked by pre-registration guard |

## Quick Start

### Installation

Prerequisites: Python 3.12 and `uv`.

```bash
# Clone repository
git clone https://github.com/vermapraveen/Pragmatic-KG.git
cd Pragmatic-KG

# Install all dependencies (core, experiments, llm, ui, dev)
uv sync --all-extras

# Verify local installation with the offline test suite
uv run pytest
```

### Offline Inspection and CLI Usage

The system operates fully offline without external API keys using synthetic fixtures and deterministic mock handlers:

```bash
# Verify graph build and schema synchronization
uv run aimkg build --check

# Validate knowledge base against SHACL shapes
uv run aimkg validate --warnings

# Check OWL 2 RL deductive closure and consistency
uv run aimkg reason

# Run competency questions against the seed graph
uv run aimkg cq

# Execute a query template (e.g., trade-offs of hybrid search)
uv run aimkg query tradeoffs --param target=hybrid-search

# Three-valued truth query (returns false via disjointness)
uv run aimkg ask rag type Principle

# Query the graph via SPARQL intent routing (no LLM required)
uv run aimkg discover "Which principle motivates permission-aware retrieval?" --mode sparql

# Launch the interactive Streamlit workbench
uv run streamlit run ui/app.py --server.address localhost
```

### Optional External LLM Setup

To use generative discovery modes, automated ingestion, or LLM-based triage, configure an OpenAI-compatible endpoint:

```bash
# Create local configuration (gitignored)
cp .env.example .env

# Edit .env with your endpoint credentials:
# LLM_CLIENT_ID=<id>
# LLM_CLIENT_SECRET=<secret>
# LLM_ENDPOINT=<url>
# LLM_MODEL_NAME=<model>
# LLM_TOKEN_URL=<token-url>

# Verify endpoint connectivity
uv run aimkg llm ping
```

## Reproducing Experiments

### Synthetic Smoke Runs

To verify the experimental harness without consuming API credits or downloading external models:

```bash
# Slice retrieval pipeline smoke run (synthetic 8-doc corpus)
uv run aimkg experiment run slice-retrieval --smoke

# 5-arm discovery comparison smoke run (mock LLM)
uv run aimkg experiment run architecture-comparison --smoke

# Execute all 14 evaluation laboratory suites with mock models
uv run aimkg lab run --llm mock
```

### Pre-registered Benchmark Workflow

To execute empirical benchmarks against real corpora (e.g., SciFact):

1. Review the experiment specification in `experiments/configs/slice-retrieval.yaml`.
2. Open `experiments/predictions/slice-retrieval.yaml`. Record your predicted effect directions (`>`, `<`, `=`) and numerical interval bounds for hypotheses H1 through H7.
3. Commit the prediction file to Git:
   ```bash
   git add experiments/predictions/slice-retrieval.yaml
   git commit -m "Pre-register hypotheses for slice-retrieval"
   ```
4. Run the benchmark:
   ```bash
   uv run aimkg experiment run slice-retrieval
   ```
   The runner validates Git clean status, verifies that predictions were committed prior to execution, downloads and checksums the SciFact corpus, runs BM25, MiniLM dense retrieval, RRF fusion, and cross-encoder reranking, and outputs results with 95% bootstrap confidence intervals to `experiments/results/slice-retrieval/`.

## Project Layout

```
proj_ai_patterns/
  ai-mkg-spec.md            # Foundational system specification
  ontology/                 # OWL 2 RL meta-classes and property axioms
  shapes/                   # SHACL shapes (structural, type-specific, learning contract)
  data/
    seed/cards/             # Curated YAML entity cards (40 seed concepts)
    seed/redirects.yaml     # Deprecated ID mappings ensuring URI stability
    proposed/               # Compiled graph of all active assertions (graph.ttl)
    approved/               # Compiled graph of verified, human-approved assertions
    inferred/               # Materialized inferences with derivation triples
    staging/                # Staged candidate cards from batch ingestion
    raw/                    # Unprocessed source documents for extraction
  competency/               # 18 competency questions with fixture and seed targets
  queries/
    cq/                     # Competency question SPARQL definitions
    templates/              # Reusable queries (trade-offs, alternatives, gaps)
    rules/                  # SPARQL CONSTRUCT forward-chaining rules
  sources/                  # Canonical bibliography and verification ledger
  inventory/                # 477-item concept inventory and disposition mapping
  experiments/
    configs/                # Benchmark configurations (SciFact, architecture comparison)
    predictions/            # Pre-registered hypotheses checked before runs
    fixtures/               # Golden question set, synthetic corpus, calibration data
    registry.yaml           # Machine-readable suite catalog (14 test suites)
  src/aimkg/
    compile.py              # YAML-to-RDF compilation and provenance builder
    reasoning.py            # owlrl deductive closure and consistency verification
    access.py               # Template runner, derivation metadata, and 3-valued logic
    retrieval/              # BM25, dense bi-encoder, RRF fusion, cross-encoder
    discovery/              # Engine for SPARQL, RAG, Graph-RAG, and bounded agent
    curation/               # Ingestion, quote verification, and batch expansion
    lab/                    # Suite runners, test oracles, and calibration
    ui/                     # Multi-page Streamlit workbench
  ui/app.py                 # Streamlit entry point
  tests/                    # Pytest test suite (179 tests across unit, shapes, reasoning)
```

## Related Work and Positioning

| Project / Framework | Primary Focus | Distinction in this Project |
|---|---|---|
| Design Patterns (Gamma et al., 1994) / Pattern Languages | Object-oriented software architecture | Extends pattern languages to AI engineering, formalizing forces, contraindications, and reified empirical assertions in RDF/OWL. |
| Knowledge Graphs (Hogan et al., 2021) | Factual relational knowledge (e.g., Wikidata, DBpedia) | Models architectural meta-knowledge (principles, failure modes, metrics, test patterns) rather than domain entity facts. |
| Graph RAG (Edge et al., 2024) | Corpus summarization via community clusters | Uses the knowledge graph as both an architectural subject and a structured retrieval index; supports formal logical inference over retrieved paths. |
| BEIR (Thakur et al., 2021) | Heterogeneous retrieval evaluation benchmark | Incorporates BEIR datasets (SciFact) within a strict pre-registration harness requiring committed hypotheses before run execution. |
| RAGAS (Es et al., 2023) / DeepEval | Heuristic metric evaluation for RAG pipelines | Complements heuristic evaluators with formal SHACL contract validation, metamorphic relation testing, and calibrated judge bounds. |

## Limitations and Roadmap

### Current Limitations
- Knowledge Base Breadth: Exactly 40 entities are curated in the seed graph. The remaining 437 terms in the discussion inventory remain in pending triage or unpromoted staging.
- Reasoning Expressivity: The ontology is restricted to OWL 2 RL; complex description logic subsumptions requiring OWL 2 DL (e.g., general existential quantifications on LHS) cannot be derived by the rule engine.
- Experimental Data: No production benchmark scores on real corpora are committed. Real evaluations are gated behind pre-registered predictions.
- Human Label Volume: The auxiliary LLM judge currently has 0 human calibration labels recorded (`experiments/fixtures/judge-calibration.yaml`), preventing its automated use as an oracle.

### Research Roadmap
- Phase 8 Completion: Human review and selective promotion of the 69 staged candidate cards in `data/staging/batch-47b18c3163/` to expand the curated base beyond 100 entities.
- Pre-registered SciFact Run: Execution of the slice retrieval benchmark across BM25, dense retrieval, RRF hybrid search, and cross-encoder reranking once predictions are logged.
- Five-Arm Architecture Study: Full execution of the matched comparison (LLM-only vs. RAG vs. Graph-RAG vs. Ontology Retrieval vs. Ontology Reasoning) on the 20-item golden discovery set.
- Continuous CI Runner Integration: Execution of scheduled ingestion and verification pipelines on hosted GitLab CI infrastructure.

## Data and Licensing

- Software Codebase: License: TBD (no root LICENSE file currently committed).
- SciFact Dataset: Sourced via BEIR. Created by Wadden et al. (2020), licensed under CC BY-NC 4.0.
- Models:
  - `sentence-transformers/all-MiniLM-L6-v2`: Apache-2.0.
  - `cross-encoder/ms-marco-MiniLM-L-6-v2`: Apache-2.0.
- Vocabularies: W3C OWL 2, SHACL, SKOS, PROV-O, and Dublin Core are subject to W3C and DCMI software notices.

## Citation

```bibtex
@software{verma2026aimkg,
  author = {Verma, Praveen},
  title = {AI-MKG: An Evidence-Aware Semantic Knowledge Graph for AI Engineering},
  year = {2026},
  version = {0.1.0},
  url = {https://github.com/vermapraveen/Pragmatic-KG}
}
```

## Acknowledgements

Parts of this codebase were developed with AI coding assistants under the author's design and review.
