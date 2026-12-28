# Phases

Build in this order, one feature at a time.

## Phase 1, beta

Goal: about 10 people use the core loop, so Check-in answers start arriving early.

1. FEAT-001 Account and access
2. FEAT-002 Core tasks
3. FEAT-003 Decision workspace
4. FEAT-004 Decide and Check-in
5. FEAT-005 Daily Plan and Today
6. FEAT-006 Google Calendar

Before inviting users:

- Every beta feature is verified.
- `docs/SECURITY.md` holds a threat model for sign-in, row-level security, Google tokens, prompt injection and Check-in links. It is drafted by the end of FEAT-001 and reviewed here.
- Each AI use in the beta has an eval set of at least 15 cases that passes. Evals run in CI whenever a prompt changes.
- Privacy policy and terms are published.
- Check-in emails arrive (SPF and DKIM set up).
- The Google app is set to "in production". In "testing", calendar access would expire every 7 days.

## Phase 1, after beta starts

7. FEAT-007 Ledger and Calibration
8. FEAT-008 Decision extras
9. FEAT-009 Task extras
10. FEAT-010 Focus and Daily Goals
11. FEAT-011 AI chat and search
12. FEAT-012 Personalisation and notifications

Before public launch:

- All 58 REQs are verified.
- The threat model also covers file uploads, AI chat and Google sign-in.
- Every AI use has a passing eval set of at least 15 cases.
- Google has verified the app, which needs a domain you own, a privacy policy and the final product name.
- AI cost per simulated user per day has been measured.

## Beta targets, first 8 weeks

| Measure | Target |
|---|---|
| First Daily Plan accepted and first Decision logged within 24 hours | 40% of sign-ups |
| Check-ins answered | 50%; reconsider the product if under 25% after 6 weeks |
| Active on 3 or more days in week 4 | 25% |
| Decisions logged per active user per week | 2 |

## Later phases, not specified yet

Each one is grilled and specified before it is built.

| Phase | Scope |
|---|---|
| 2 | Goals, habits, mood and energy, manual expenses, reports, coach, billing and Tiers, web push, Arabic |
| 3 | AI actions that wait for approval: calendar changes, sending email, research |
| 4 | Native mobile apps, offline use, voice |
| 5 | Backlog: team decisions, messaging assistants, other integrations |
