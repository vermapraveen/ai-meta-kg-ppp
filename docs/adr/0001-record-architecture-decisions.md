# ADR 0001 — Record architecture decisions; repository conventions

- Status: Proposed
- Date: 2026-11-30
- Deciders: learner (owner), implementing agent (drafter)

## Context
The spec (§2.1) splits decisions between the implementing agent and the learner. Decisions that shape
understanding — modeling, classification, reasoning scope — must be explicit, reviewable and revisable.

## Decision
1. Decisions are recorded as ADRs in `docs/adr/NNNN-title.md` with Status `Proposed | Accepted | Superseded`.
   Only the learner moves an ADR to `Accepted` (gates check this; see `aimkg gates`).
2. The repository root *is* the `ai-mkg/` directory of spec §7; the Python package lives in `src/aimkg/`
   with sub-packages matching the spec's `src/{curation,reasoning,retrieval,evaluation,...}` as they are needed.
3. Knowledge is **authored as YAML cards** (`data/seed/cards/*.yaml`) and **compiled** to RDF/Turtle
   (`data/proposed/graph.ttl`, `data/approved/graph.ttl`). Turtle is the canonical *published* representation;
   YAML is the authoring surface because the learner edits prose-heavy fields (forces, misconceptions) far
   more often than triples. The compiler is deterministic; `aimkg build --check` fails CI if outputs are stale.
4. Named graphs: `proposed` (everything, any status), `approved` (only human-approved records whose
   references are all approved and whose evidence cites verified sources), `inferred` (reasoner output, Phase 5).
5. Dependencies are pinned in `uv.lock`; `[tool.uv] exclude-newer` keeps resolution to releases ≥7 days old.

## Consequences
- Turtle is generated, so hand edits to `data/{proposed,approved}` are overwritten. Edit cards instead.
- Structural errors (bad ids, unknown keys, self-approval) fail at compile time; semantic errors
  (dangling references, missing fields) are reported by SHACL so the shapes stay the single source of truth.
