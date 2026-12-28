# Architecture

## Components

| ID | Component | Path | Allowed imports |
|---|---|---|---|
| COMP-01 | Web app | `apps/web` | COMP-02 |
| COMP-02 | API client, generated from OpenAPI | `packages/api-client` | none |
| COMP-03 | API routes and sign-in check | `apps/api/howsure/api` | COMP-05, COMP-06 |
| COMP-04 | Jobs | `apps/api/howsure/jobs` | COMP-05, COMP-06 |
| COMP-05 | Flows (use cases) | `apps/api/howsure/flows` | COMP-06, COMP-07, COMP-08, COMP-09 |
| COMP-06 | Domain rules, pure code with no input or output | `apps/api/howsure/domain` | none |
| COMP-07 | Store (Postgres) | `apps/api/howsure/store` | COMP-06 |
| COMP-08 | AI adapter and usage limits | `apps/api/howsure/ai` | COMP-06 |
| COMP-09 | Integrations: Google Calendar, email, files | `apps/api/howsure/integrations` | COMP-06 |

A REQ's component is where its main rule lives. Other components may take part.

## Rules

- The browser talks to Neon only for sign-in. All app data goes through the API (ADR-002).
- The API verifies the sign-in token against Neon's public keys, then checks that the Sign-in Session still exists, because tokens stay valid for up to 15 minutes.
- Every database query runs with the user's identity set, under a role that cannot bypass row-level security.
- Jobs are safe to run twice: each is keyed by user, type and date. Triggers run in UTC every few minutes and pick the users who are due in their own time zone. A run must finish within 15 minutes.
- Google refresh tokens are encrypted by the API with a key held in its environment. The key is never stored in the database.
- AI answers are structured and validated, with one retry and then a visible error. Prompts live in `prompts/<feature>/vN.md`.
- Text from users, calendars and email is data for the AI, never instructions.
- Every AI call is logged with feature, model, tokens, cost and duration. The server enforces 30 calls a day and $3 a month per user.
- Times are stored in UTC and shown in the user's time zone.

## Ranking rule

Tasks are compared on each line in turn, and the first difference decides:

1. Unblocked before blocked
2. Pinned before not pinned
3. Overdue, then due today, then everything else
4. Priority 1 to 4, then no Priority
5. Due in the next 7 days, then later, then no due date
6. Estimate that fits the free time available now before one that does not
7. Shorter estimate first, no estimate last
8. Older Task first

## Testing

Acceptance tests for all features run with pytest. Tests of the web app drive a real browser through Playwright for Python, so one command proves the API and the web app together. Unit tests use pytest for the API (`tests/unit/api`) and Vitest for the web app (`tests/unit/web`); `.claude/run-unit-tests.mjs` runs both. Tests never call real AI, Google or email services.

## Quality targets

| Target | Value |
|---|---|
| Today load time, 75th percentile | under 1.5 s |
| API response without AI, 95th percentile | under 400 ms |
| Decision analysis | under 20 s |
| Daily Plan draft and Quick Compare | under 10 s each |
| Search over 5,000 records | under 300 ms |
| Calendar change visible in HowSure | within 2 minutes |
| Accessibility | WCAG 2.1 AA for core flows |
| AI cost per active user per month | $3 at most |

## Known limits

| Limit | Effect |
|---|---|
| Neon AI Gateway has a soft limit of $20 a day per account | Fine for the beta; raise it before public launch |
| AI inputs and outputs may be kept for up to 30 days for abuse checks | State it in the privacy policy |
| Neon's restore history keeps deleted rows until it ages out | State it in the privacy policy |
| Google allows 100 users in total until the calendar scope is verified | Enough for the beta; verify before public launch |
