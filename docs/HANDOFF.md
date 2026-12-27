# Handoff

The Stop hook rewrites the auto block below. Read it at session start; never @-import it.

## Setup, 2026-12-27

- Solo Harness 3.2 installed (source commit 41f8b53). `analyze` is clean. No feature started.
- The two-language config was tried on a throwaway feature: `record-red`, `freeze` and `verify` worked, and a failing web unit test stopped `verify`.
- Tests lock automatically (`freeze: auto`), one PR per feature. Both are set in `.loop.json`.
- `kickoff` is protected like `main`: code goes on `feat/feat-001` and so on.

Before FEAT-001's tests are written:

- Scaffold the apps: `apps/api` (FastAPI, `uv.lock`) and `apps/web` (Next.js). Use npm workspaces, with `vitest` and `jsdom` installed at the repo root.
- Make `python3` the environment that has the API and pytest, with Playwright for the web tests.
- Add shared test fixtures in `tests/acceptance/conftest.py`. That file, `pytest.ini` and `vitest.config.mts` lock with FEAT-001.
- Tests that need Postgres read its address from `TEST_DATABASE_URL`. Never point it at real data.
- Build from one clone. Locked-test records live in `.harness/`, which git ignores, so a fresh clone starts from zero.

Not decided yet, ask Harris: ranking order, outcome rating when a Decision is replaced, whether "do nothing" counts in the 2 to 6 Options, adding the PRD's threat model and AI evals to PHASES.md. FEAT-002 to FEAT-012 also don't list `apps/api/migrations/**` in Paths, though most store new data.
