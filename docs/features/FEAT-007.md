# FEAT-007: Ledger and Calibration

Phase 1 (after beta starts)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-035 | Calibration shows the Brier score and stated Confidence against actual success for each bucket, once 10 Decisions have an Outcome Rating. (PRD: REQ-LED-004) | COMP-06 |
| REQ-036 | The Ledger lists all Decisions with search, a timeline and filters for category, status, Confidence and outcome, and exports to CSV. (PRD: REQ-LED-005) | COMP-05 |
| REQ-037 | HowSure shows Insights over the user's past Decisions, each citing the Decisions it used. (PRD: REQ-LED-006) | COMP-08 |

## Acceptance

- REQ-035.a: For the Calibration fixture, the Brier score and every bucket match the hand-computed values.
- REQ-035.b: With 9 rated Decisions Calibration is hidden and says how many are still needed; with 10 it is shown with the sample size.
- REQ-035.c: A Decision counts from its first Outcome Rating, always using its latest one, and is marked "early" until it is `reviewed` or `archived`.
- REQ-036.a: Combining filters shows only the Decisions that match all of them.
- REQ-036.b: The CSV holds exactly the Decisions shown by the current filters.
- REQ-037.a: Every Insight links to the Decisions it cites, and all of them belong to the user.
- REQ-037.b: No Insight is shown for a category with fewer than 5 rated Decisions.
- REQ-037.c: Every number in an Insight is computed in code and matches the cited Decisions.

## Edge cases

- EC-1: Confidence below 50% goes into a single "under 50%" bucket.
- EC-2: Confidence of exactly 60% belongs to the 60-70% bucket, and 100% to the 90-100% bucket.
- EC-3: A bucket with no Decisions is shown as empty, not as 0% success.
- EC-4: Quick Compare Decisions have no Confidence and are left out of Calibration.

## Paths

- `apps/api/howsure/api/ledger.py` (planned)
- `apps/api/howsure/flows/ledger.py` (planned)
- `apps/api/howsure/domain/calibration.py` (planned)
- `apps/api/migrations/**` (planned)
- `prompts/insights/v1.md` (planned)
- `apps/web/app/ledger/**` (planned)
- `tests/acceptance/test_ledger_and_calibration.py` (planned)

## Open questions

- none
