# FEAT-010: Focus and Daily Goals

Phase 1 (after beta starts)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-048 | A user can start a Focus Session on the Next Action, which shows only that Task and records the minutes. (PRD: REQ-PLAN-004) | COMP-05 |
| REQ-049 | A user can set up to 3 Daily Goals, and Today shows the percentage done. (PRD: REQ-PLAN-007) | COMP-05 |
| REQ-050 | The Evening Review shows totals for the day: Tasks done, focus minutes, Decisions made and Check-ins answered. (PRD: REQ-DASH-003) | COMP-05 |

## Acceptance

- REQ-048.a: A finished Focus Session is stored with its start, end and Task.
- REQ-048.b: Reloading the page during a Focus Session resumes it with the correct elapsed time.
- REQ-049.a: With 3 Daily Goals set and 1 done, Today shows 33%.
- REQ-049.b: A fourth Daily Goal is rejected.
- REQ-050.a: Every total equals the count in the database for that date in the user's time zone.

## Edge cases

- EC-1: Only one Focus Session can run at a time: starting another asks to end the first.
- EC-2: No Daily Goals are set: Today shows a prompt instead of 0%.
- EC-3: A Focus Session that crosses midnight counts its minutes on the day they happened.

## Paths

- `apps/api/howsure/flows/focus.py` (planned)
- `apps/api/howsure/flows/daily_goals.py` (planned)
- `apps/api/migrations/**` (planned)
- `apps/web/app/focus/**` (planned)
- `tests/acceptance/test_focus_and_daily_goals.py` (planned)

## Open questions

- none
