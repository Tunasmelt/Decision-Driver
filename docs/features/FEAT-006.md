# FEAT-006: Google Calendar

Phase 1 (beta)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-028 | A user can connect Google Calendar with read-only access, choose which calendars to use, and disconnect. (PRD: REQ-CAL-001) | COMP-09 |
| REQ-029 | Calendar Events stay in sync through incremental sync, with Google push notices or polling as a fallback. (PRD: REQ-CAL-002) | COMP-04 |
| REQ-030 | Time Blocks are stored in HowSure, shown beside Calendar Events, and never written to Google. (PRD: REQ-CAL-003) | COMP-05 |
| REQ-031 | Free time is computed from Calendar Events and working hours. (PRD: REQ-CAL-004) | COMP-06 |
| REQ-032 | Google refresh tokens are encrypted by the API before storage and never reach the browser or the logs. (PRD: REQ-SEC-002) | COMP-07 |
| REQ-033 | HowSure warns when estimates in the Daily Plan exceed 85% of free time, and proposes what to defer. (PRD: REQ-PLAN-002) | COMP-06 |
| REQ-034 | "I'm behind" fits the rest of the Daily Plan into the remaining free time and shows the differences first. (PRD: REQ-PLAN-005) | COMP-05 |

## Acceptance

- REQ-028.a: After connecting, Calendar Events from the chosen calendars appear in HowSure.
- REQ-028.b: Only a read-only calendar scope is requested, and only when the user connects a calendar.
- REQ-028.c: Disconnecting revokes the token at Google and removes the stored Calendar Events.
- REQ-029.a: A Calendar Event that is created, moved or deleted in Google shows the same change after the next sync.
- REQ-029.b: When Google rejects an expired sync token, a full sync runs and leaves no duplicates.
- REQ-030.a: A Time Block that overlaps a busy Calendar Event is flagged as a conflict.
- REQ-030.b: Creating a Time Block makes no write request to Google.
- REQ-031.a: For the free-time fixtures, including both daylight saving changes, the free slots match exactly.
- REQ-031.b: A busy all-day Calendar Event leaves no free time that day, and one marked free changes nothing.
- REQ-032.a: The stored value is ciphertext and does not contain the token.
- REQ-032.b: No API response and no log line contains a token.
- REQ-033.a: With 100 free minutes, 85 estimated minutes give no warning and 86 do.
- REQ-033.b: The proposal defers the lowest-ranked Tasks first and moves nothing until the user accepts.
- REQ-034.a: The differences are shown before anything changes, and cancelling leaves the Daily Plan unchanged.
- REQ-034.b: After accepting, no Time Block starts in the past or overlaps a busy Calendar Event.

## Edge cases

- EC-1: Google access has expired or was withdrawn: the Daily Plan uses working hours only and Today shows a reconnect banner.
- EC-2: Two Calendar Events overlap: the shared time is counted as busy once.
- EC-3: A Calendar Event runs past midnight or was created in another time zone: free time is still correct on both days.
- EC-4: "I'm behind" is used with no free time left: every remaining Task is proposed for deferral.
- EC-5: A Calendar Event title that reads like an instruction to the AI has no effect on the Daily Plan.

## Paths

- `apps/api/howsure/api/calendar.py` (planned)
- `apps/api/howsure/flows/calendar.py` (planned)
- `apps/api/howsure/domain/free_time.py` (planned)
- `apps/api/howsure/integrations/google_calendar.py` (planned)
- `apps/api/howsure/store/secrets.py` (planned)
- `apps/api/howsure/jobs/calendar_sync.py` (planned)
- `apps/api/migrations/**` (planned)
- `apps/web/app/today/timeline/**` (planned)
- `tests/acceptance/test_google_calendar.py` (planned)

## Open questions

- none
