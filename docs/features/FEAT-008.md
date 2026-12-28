# FEAT-008: Decision extras

Phase 1 (after beta starts)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-038 | A Pre-mortem lists 3 to 5 AI stories of how the chosen Option could go badly; the user picks which to prevent. (PRD: REQ-DEC-007) | COMP-08 |
| REQ-039 | AI drafts 3 to 7 Next Steps for the chosen Option, which become Tasks linked to the Decision when accepted. (PRD: REQ-DEC-009) | COMP-08 |
| REQ-040 | Quick Compare takes a few options and returns an AI pick with a two-line reason, saved with status `quick` and upgradable to a full Decision. (PRD: REQ-DEC-010) | COMP-05 |
| REQ-041 | A list shows all open Decisions ordered by deadline. (PRD: REQ-DEC-011) | COMP-05 |

## Acceptance

- REQ-038.a: The Pre-mortem shows between 3 and 5 stories, each with a proposed way to prevent it.
- REQ-038.b: Accepting a prevention step creates one Task linked to the Decision; ignored ones create nothing.
- REQ-039.a: No Task exists until the user accepts the Next Steps.
- REQ-039.b: The Decision shows progress over its linked Tasks, for example "2/5 done".
- REQ-040.a: Quick Compare works without Criteria and is saved in the Ledger with status `quick`.
- REQ-040.b: A Quick Compare gets exactly one Check-in, due after 7 days.
- REQ-040.c: Upgrading keeps the title and Options and sets the status to `open`.
- REQ-041.a: Open Decisions are ordered by nearest deadline, with those without a deadline last.
- REQ-041.b: A Decision leaves the list as soon as it is decided.

## Edge cases

- EC-1: AI is unavailable: Next Steps can be added by hand, and Quick Compare lets the user record their own pick.
- EC-2: The AI returns too few or too many stories or Next Steps: it is treated as an invalid AI answer, retried once, then shown as an error.
- EC-3: Upgrading a Quick Compare removes its pending 7-day Check-in.

## Paths

- `apps/api/howsure/flows/premortem.py` (planned)
- `apps/api/howsure/flows/next_steps.py` (planned)
- `apps/api/howsure/flows/quick_compare.py` (planned)
- `apps/api/migrations/**` (planned)
- `prompts/pre-mortem/v1.md` (planned)
- `prompts/next-steps/v1.md` (planned)
- `prompts/quick-compare/v1.md` (planned)
- `apps/web/app/decisions/quick/**` (planned)
- `tests/acceptance/test_decision_extras.py` (planned)

## Open questions

- none
