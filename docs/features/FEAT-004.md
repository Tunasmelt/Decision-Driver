# FEAT-004: Decide and Check-in

Phase 1 (beta)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-019 | A user decides by choosing an Option, writing an Expected Outcome and setting Confidence from 0 to 100%; an optional note can be added. These values are then locked. (PRD: REQ-DEC-008) | COMP-05 |
| REQ-020 | Deciding creates Check-ins at 7, 30 and 90 days, which the user can change for each Decision. (PRD: REQ-LED-001) | COMP-05 |
| REQ-021 | A Check-in shows the objective, chosen Option, Expected Outcome and Confidence, and asks for an Outcome Rating from 1 to 5, what happened and what the user would do differently. It can be answered in the app or from a signed email link. (PRD: REQ-LED-002) | COMP-05 |
| REQ-022 | Answering the last Check-in sets the Decision to `reviewed`. The latest Outcome Rating counts as a success when it is 4 or 5. (PRD: REQ-LED-003) | COMP-06 |
| REQ-023 | HowSure emails the user when the Daily Plan is ready, a Check-in is due, a Decision deadline is within 24 hours, and, if they opted in, when the Top 3 was missed. Each type can be turned off. (PRD: REQ-NOTIF-002) | COMP-09 |

## Acceptance

- REQ-019.a: Deciding without an Expected Outcome or without actively setting Confidence is refused.
- REQ-019.b: After deciding, the status is `decided` and the time of deciding is stored.
- REQ-019.c: Any attempt to change the chosen Option, Expected Outcome or Confidence after deciding is refused by the API; adding a note still works.
- REQ-020.a: Deciding with the default schedule creates exactly 3 Check-ins, due 7, 30 and 90 days later in the user's time zone.
- REQ-020.b: Changing the schedule of one Decision leaves the Check-ins of other Decisions unchanged.
- REQ-021.a: An answer from the email link is saved without signing in.
- REQ-021.b: A link that is older than 14 days or was already used to submit an answer is refused, and offers sign-in instead.
- REQ-021.c: A link gives access to its own Check-in only.
- REQ-022.a: Answering the last Check-in changes the status from `decided` to `reviewed`.
- REQ-022.b: An Outcome Rating of 4 counts as a success and 3 does not.
- REQ-022.c: If the last Check-in stays unanswered for 14 days after it is due, the Decision becomes `reviewed` with the latest earlier Outcome Rating.
- REQ-023.a: A Check-in that falls due causes exactly one email containing its link.
- REQ-023.b: Turning a type off stops that type and leaves the other types on.
- REQ-023.c: The unsubscribe link in an email turns that type off without signing in.
- REQ-023.d: No Top 3 missed email is sent to a user who has not opted in.

## Edge cases

- EC-1: An email scanner opens the Check-in link before the user does: the link still works, because only submitting an answer uses it up.
- EC-2: The user changes their mind after deciding: they start a new Decision that replaces the old one, and the old one stays locked, becomes `archived` and gets no more Check-ins.
- EC-3: A Decision becomes `reviewed` without any answered Check-in: it has no outcome and is left out of Calibration.
- EC-4: The email job runs twice for the same Check-in: only one email is sent.
- EC-5: The email provider fails: sending is retried, and the Check-in is still shown as due in the app.
- EC-6: The user replaces a `decided` Decision: HowSure first asks for an Outcome Rating of the old one, which the user can skip. The latest Outcome Rating it has still counts in Calibration, and with none it is left out.

## Paths

- `apps/api/howsure/api/checkins.py` (planned)
- `apps/api/howsure/flows/deciding.py` (planned)
- `apps/api/howsure/flows/checkins.py` (planned)
- `apps/api/howsure/domain/outcomes.py` (planned)
- `apps/api/howsure/integrations/email.py` (planned)
- `apps/api/howsure/jobs/checkins.py` (planned)
- `apps/api/migrations/**` (planned)
- `apps/web/app/check-in/**` (planned)
- `tests/acceptance/test_decide_and_check_in.py` (planned)

## Open questions

- none
