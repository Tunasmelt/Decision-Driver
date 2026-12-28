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

## Spec changes, 2026-12-28

Harris approved all four, and they are in the docs: Priority ranks right after overdue and due today; replacing a Decision asks for an Outcome Rating; "do nothing / wait" counts as an Option; the threat model and AI evals are in PHASES.md. FEAT-002 to FEAT-012 now list the migrations folder in Paths.

<!-- auto:start -->
Updated: 2026-12-28T11:59:55.154Z
Branch: feat/feat-001
Last commits:
- 7a362b7 FEAT-001: shared colours and web notes
- 4065740 FEAT-001: database, sign-in check, profile, export and account deletion
- f401e7e FEAT-001: lock the acceptance tests
Features:
- FEAT-001: frozen (baseline FEAT-001-b1). Next: brief FEAT-001 feature-dev, commit, then verify FEAT-001
Active run: FEAT-001-feature-dev-003 (running)
<!-- auto:end -->
