# FEAT-005: Daily Plan and Today

Phase 1 (beta)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-024 | At the user's chosen time each morning, HowSure drafts a Daily Plan: Top 3, an ordered Task list, suggested Time Blocks and a one-line reason for each Top 3 item. (PRD: REQ-PLAN-001) | COMP-05 |
| REQ-025 | "What should I do next?" returns one Next Action with a reason, using the time, the Daily Plan order, blocked Tasks, the next Calendar Event and energy if logged. (PRD: REQ-PLAN-003) | COMP-06 |
| REQ-026 | The Evening Review shows what was done, lets the user roll over or drop the rest, and takes one line of learning plus optional mood and energy. (PRD: REQ-PLAN-006) | COMP-05 |
| REQ-027 | Today shows the Top 3, the Next Action, open Decisions with deadlines, Check-ins due, deadlines in the next 7 days and the Task list. (PRD: REQ-DASH-001) | COMP-01 |

## Acceptance

- REQ-024.a: The draft exists at the chosen time in the user's time zone, and there is never more than one Daily Plan per user and date.
- REQ-024.b: The Daily Plan stays a draft until the user accepts it, and the user can reorder and swap items first.
- REQ-024.c: A blocked, done or dropped Task never appears in the Top 3.
- REQ-025.a: Exactly one Next Action is returned, and it is never a blocked, done or dropped Task.
- REQ-025.b: Skipping returns a different Task; after 3 skips HowSure stops offering more and shows the Task list.
- REQ-025.c: When there is nothing to do, it says so instead of returning a Next Action.
- REQ-026.a: A rolled-over Task appears in the next day's draft Daily Plan.
- REQ-026.b: A dropped Task gets the status dropped and does not appear in the next draft.
- REQ-026.c: The Evening Review can be saved with mood and energy left empty.
- REQ-027.a: Each card opens the record it shows.
- REQ-027.b: An open Decision past its deadline is highlighted.
- REQ-027.c: A brand-new user sees a prompt to add a first Task or Decision instead of empty cards.

## Edge cases

- EC-1: AI is unavailable in the morning: the Daily Plan is drafted from the ranking rule, without reasons.
- EC-2: The user has fewer than 3 Tasks: the Top 3 shows only those that exist.
- EC-3: The user changes time zone: existing Daily Plans keep their date and the next one uses the new time zone.
- EC-4: The chosen time falls in an hour that daylight saving skips or repeats: exactly one Daily Plan is drafted.

## Paths

- `apps/api/howsure/api/daily_plan.py` (planned)
- `apps/api/howsure/flows/daily_plan.py` (planned)
- `apps/api/howsure/domain/next_action.py` (planned)
- `apps/api/howsure/jobs/morning.py` (planned)
- `apps/api/migrations/**` (planned)
- `prompts/daily-plan-reasons/v1.md` (planned)
- `apps/web/app/today/**` (planned)
- `tests/acceptance/test_daily_plan_and_today.py` (planned)

## Open questions

- none
