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
Updated: 2026-12-28T13:44:36.079Z
Branch: feat/feat-003
Last commits:
- 45b7a8c FEAT-003: AI analysis and suggestions, with limits per user
- 6188ad5 FEAT-003: scoring, Decision tables and Decision API
- aa86bf7 FEAT-003: lock the acceptance tests
Features:
- FEAT-001: verified (baseline FEAT-001-b1). Next: brief FEAT-001 verifier (audit), then the human runs accept FEAT-001
- FEAT-002: verified (baseline FEAT-002-b1). Next: brief FEAT-002 verifier (audit), then the human runs accept FEAT-002
- FEAT-003: frozen (baseline FEAT-003-b1). Next: brief FEAT-003 feature-dev, commit, then verify FEAT-003
Active run: FEAT-003-feature-dev-014 (running)
<!-- auto:end -->

## FEAT-001, 2026-12-28

- Built in two slices (API, then web), audited once, fixed, verified again. `docs/interfaces/FEAT-001.md` is the agreed interface.
- New machine: run `bash scripts/dev-setup.sh`. Locked-test records are on the branch `harness-records`. After each lock and each green `verify`, run `bash scripts/backup-locked-tests.sh "<why>"`.
- After changing API routes, run `npm run api-client`.
- `apps/web/proxy.ts` lists the sign-in calls that may pass. A feature that needs another one (Google sign-in, for example) adds it there.
- New tables with user data follow the rules at the top of `apps/api/migrations/0001_account.sql`.
- Before the beta: a Neon scheduled trigger for `howsure.jobs.google_revoke`; try sign-in, emails and account deletion on real Neon, as tests use a local stand-in; the open rows in `docs/SECURITY.md`.
- Waiting for Harris: ADR-005, and whether to add a way to resend an expired sign-up link.

## FEAT-002, 2026-12-28

- Built in two slices (ranking and API, then web), audited once, fixed, verified again. `docs/interfaces/FEAT-002.md` is the agreed interface. Its branch is stacked on `feat/feat-001`.
- `tests/unit/api/test_tasks_in_database.py` tests ownership and concurrent changes against a real throwaway database. Later features with user data should do the same.
- Every change to Tasks takes `lock_sign_in_account` first, so one user's changes run one after the other.
- Left as they are: a due time in the hour that a clock change skips comes back an hour later; the delete dialog counts the Subtasks known when the page was loaded.
- Ranking line 6 (estimate fits the free time) never changes the order, because line 7 (shorter first) already sorts the same way. The spec is unchanged.
- Waiting for Harris: the navigation doesn't mark "Tasks" on Task pages, and a form is lost when the Sign-in Session ends before Save. Both are in `components/shell`, outside FEAT-002's Paths.

BLOCKED, 2026-12-28: FEAT-003 needs files outside its Paths. REQ-015 (AI suggests Criteria) is a small job with its own prompt, but Paths list only `prompts/decision-analysis/v1.md`. PHASES.md also asks for an eval set of at least 15 cases per AI use, and no Path holds one. Proposed: add `prompts/criteria-suggestion/v1.md` and `evals/**`. Waiting for Harris.

Unblocked, 2026-12-28: Harris approved both paths, and they are in FEAT-003.
