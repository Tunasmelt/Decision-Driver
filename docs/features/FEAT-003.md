# FEAT-003: Decision workspace

Phase 1 (beta)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-013 | A user can create a Decision with title, objective, deadline, category (work, money, personal, people, other), importance (low, medium, high) and reversibility (easy, hard, one-way). (PRD: REQ-DEC-001) | COMP-05 |
| REQ-014 | A Decision has 2 to 6 Options, each with description, rough cost and rough time. A "do nothing / wait" Option that can be switched off counts as one of them. (PRD: REQ-DEC-002) | COMP-05 |
| REQ-015 | A user can add Criteria with a weight from 1 to 5, and AI can suggest up to 5 from the objective. (PRD: REQ-DEC-003) | COMP-05 |
| REQ-016 | AI analyses each Option: pros, cons, risks with likelihood and impact, short-term and long-term impact, a cost-benefit note and unanswered questions. (PRD: REQ-DEC-004) | COMP-08 |
| REQ-017 | The Scoring Matrix holds a 1 to 5 score for each Option and Criterion; AI proposes scores with a one-line reason and the user can edit any cell. Option Score = sum(weight x score) / sum(weight x 5) x 100, computed in code. (PRD: REQ-DEC-005) | COMP-06 |
| REQ-018 | The workspace shows the Option with the highest Option Score and which single weight change of 1 would make a different Option win. (PRD: REQ-DEC-006) | COMP-06 |

## Acceptance

- REQ-013.a: A saved Decision has status `open` and returns the same values when it is opened again.
- REQ-013.b: A Decision without a title or an objective is rejected with a message.
- REQ-014.a: A new Decision starts with the "do nothing / wait" Option switched on.
- REQ-014.b: Asking for analysis with fewer than 2 Options is refused with a message; "do nothing / wait" counts as one while it is on.
- REQ-014.c: A seventh Option is rejected; "do nothing / wait" counts as one while it is on.
- REQ-015.a: Suggested Criteria are shown as drafts and are not part of the Decision until the user accepts them.
- REQ-015.b: A weight outside 1 to 5 is rejected.
- REQ-016.a: A valid AI answer shows every listed section for every Option.
- REQ-016.b: The user can edit and delete any single item of the analysis, and the change is still there after reloading.
- REQ-016.c: An invalid AI answer is retried once; if the second is also invalid, the user sees an error and no partial analysis is saved.
- REQ-017.a: With weights 5 and 3 and scores 4 and 2, the Option Score is exactly 65.
- REQ-017.b: Changing a weight or a cell updates the Option Score without an AI call.
- REQ-017.c: A cell the user has edited is marked as the user's and is not overwritten when analysis runs again.
- REQ-018.a: For the sensitivity fixture, exactly the documented weight changes are listed.
- REQ-018.b: When no single weight change of 1 changes the winner, the workspace says so.

## Edge cases

- EC-1: Two Options tie for the highest Option Score: both are shown as tied and neither is called the winner.
- EC-2: A cell has no score yet: no Option Score is shown for that Option and the empty cell is pointed out.
- EC-3: AI is unavailable: the user can still add Criteria, fill in the Scoring Matrix and reach a Decision by hand.
- EC-4: The user has made 30 AI calls today or used $3 of AI this month: the server refuses the next AI call and says when it becomes available again.
- EC-5: Text inside a Decision that reads like an instruction to the AI does not change the shape of the analysis or reach any other data.

## Paths

- `apps/api/howsure/api/decisions.py` (planned)
- `apps/api/howsure/flows/decisions.py` (planned)
- `apps/api/howsure/domain/scoring.py` (planned)
- `apps/api/howsure/ai/adapter.py` (planned)
- `apps/api/howsure/ai/usage.py` (planned)
- `apps/api/howsure/store/decisions.py` (planned)
- `apps/api/migrations/**` (planned)
- `prompts/decision-analysis/v1.md` (planned)
- `prompts/criteria-suggestion/v1.md` (planned)
- `evals/**` (planned)
- `apps/web/app/decisions/**` (planned)
- `tests/acceptance/test_decision_workspace.py` (planned)

## Open questions

- none
