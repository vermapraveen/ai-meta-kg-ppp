# AGENTS.md — working notes for coding agents

## Commands
- Setup: `uv sync --all-extras` (core only: `uv sync`)
- Tests (offline): `uv run pytest`   · slow/model tests: `uv run pytest -m slow`
- Lint: `uv run ruff check src tests`
- Rebuild graphs + inventory after editing cards: `uv run aimkg build`  (CI runs `aimkg build --check`)
- Competency questions: `uv run aimkg cq [CQ01 ...]`, `uv run aimkg cq --check`
- Validate / reason / gates / review queue: `uv run aimkg validate|reason|gates|review`
- Experiments: `uv run aimkg experiment run slice-retrieval --smoke` (real run needs committed learner predictions)
- Slow/network tests (download MiniLM models, SciFact): `uv run pytest -m "slow or network"`; needs `uv sync --all-extras`

- UI: `uv run streamlit run ui/app.py --server.address localhost` (bind to localhost: the UI writes files)
- LLM: LLM Gateway via `.env` (see `.env.example`; never read or print it); offline: `--llm mock`
- Phase 4-9 commands: see README "CLI by phase"; `uv run aimkg gates` shows PASS / FAIL / LEARNER per phase

## Gotchas
- Shell heredocs on this Windows box mangle backslash escapes (backslash-n, backslash-b) inside Python
  snippets: use the edit/write tools for code containing escapes.
- `ruff` config enables extra rule families (RUF, TRY, FURB, ISC, BLE, SIM): run `uv run ruff check --fix`.
- Gateway client uses standard `httpx` OAuth client-credentials flow (`src/aimkg/llm.py`);
  no proprietary auth SDK is required.

## Rules (from ai-mkg-spec.md §2)
- Never set `review.status: approved` or `learning.status` on cards; never fill `learner_answer`,
  predictions or hypotheses' learner fields. These are learner-owned.
- Never invent citations: sources in `sources/sources.yaml` stay `status: lead` until the learner verifies them.
- Empirical relations (`mayImprove`, `mayDegrade`, `mayCause`) only appear inside `assertions`, never in `relations`.
- Generated files (`data/proposed`, `data/approved`, `inventory/inventory.csv`) are not edited by hand.
- Windows dev box: run commands through `uv run`; Python 3.12.
