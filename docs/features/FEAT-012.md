# FEAT-012: Personalisation and notifications

Phase 1 (after beta starts)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-053 | A person can sign in with Google using basic profile access only. (PRD: REQ-ACCT-002) | COMP-05 |
| REQ-054 | A user can choose a light, dark or system theme. (PRD: REQ-ACCT-004) | COMP-01 |
| REQ-055 | New users get onboarding of at most 4 steps: time zone and working hours, connect calendar, add 3 Tasks, first Decision. (PRD: REQ-ACCT-005) | COMP-01 |
| REQ-056 | A user can set how proactive HowSure is (quiet, normal, active), the AI tone (brief, detailed), AI memory on or off, and the default Check-in schedule. (PRD: REQ-ACCT-008) | COMP-05 |
| REQ-057 | The app has a notification center with an unread count. (PRD: REQ-NOTIF-001) | COMP-05 |
| REQ-058 | A user can set each notification type on or off, quiet hours, and digest or immediate delivery. (PRD: REQ-NOTIF-003) | COMP-05 |

## Acceptance

- REQ-053.a: Signing in with a new Google account creates a user.
- REQ-053.b: Signing in with Google does not request calendar access.
- REQ-054.a: The chosen theme is still active after signing in on another device.
- REQ-055.a: Every step can be skipped, and skipping all of them still opens Today.
- REQ-055.b: Onboarding is not shown again after it is finished or skipped.
- REQ-055.c: A new user finishes onboarding in under 3 minutes. [review]
- REQ-056.a: With "quiet", no proactive nudges are sent, while Check-ins and deadlines the user set still arrive.
- REQ-056.b: A changed default Check-in schedule applies to the next Decision and leaves earlier ones unchanged.
- REQ-056.c: With AI memory off, no stored preference is included in an AI call.
- REQ-057.a: A new notification raises the unread count by 1, and marking it read lowers it by 1.
- REQ-058.a: An email that falls in quiet hours is sent when quiet hours end.
- REQ-058.b: With digest on, several notifications arrive in a single email.

## Edge cases

- EC-1: A Google account has the same verified email as an existing user: it is linked to that user, not duplicated.
- EC-2: Quiet hours that cross midnight, such as 22:00 to 07:00, work on both sides of midnight.

## Paths

- `apps/api/howsure/flows/preferences.py` (planned)
- `apps/api/howsure/flows/notifications.py` (planned)
- `apps/api/migrations/**` (planned)
- `apps/web/app/onboarding/**` (planned)
- `apps/web/app/settings/notifications/**` (planned)
- `tests/acceptance/test_personalisation_and_notifications.py` (planned)

## Open questions

- none
