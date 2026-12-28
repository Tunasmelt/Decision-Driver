# FEAT-001: Account and access

Phase 1 (beta)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-001 | A person can register with email and password, verify the email, sign in, sign out and reset a forgotten password. (PRD: REQ-ACCT-001) | COMP-05 |
| REQ-002 | A user has a profile: name, time zone (detected, editable), language (English), week start day and working hours. (PRD: REQ-ACCT-003) | COMP-05 |
| REQ-003 | A user can export all their data as JSON and CSV. (PRD: REQ-ACCT-006) | COMP-05 |
| REQ-004 | A user can delete their account after a confirmation step; all live rows go and Google access is revoked within 24 hours. (PRD: REQ-ACCT-007) | COMP-05 |
| REQ-005 | Every table with user data has row-level security limiting rows to their owner. (PRD: REQ-SEC-001) | COMP-07 |
| REQ-006 | A user can list their active Sign-in Sessions and sign out of all of them. (PRD: REQ-SEC-003) | COMP-03 |
| REQ-007 | An append-only audit log records sign-in events, exports and account deletions. (PRD: REQ-SEC-004) | COMP-07 |
| REQ-008 | The web app is responsive and installable, with navigation to Today, Tasks, Decisions, Ledger and Settings. (PRD: REQ-APP-001) | COMP-01 |

## Acceptance

- REQ-001.a: A new person who registers and verifies their email can sign in and reach Today.
- REQ-001.b: Signing out makes the next request to the API fail as not signed in.
- REQ-001.c: After a password reset, the new password signs in and the old one is refused.
- REQ-002.a: Changing the time zone changes every displayed time, while the stored UTC values stay the same.
- REQ-002.b: Working hours whose end is not after their start are rejected with a message.
- REQ-003.a: The export contains every Task, Daily Plan, Decision, Option, Criterion, score and Check-in the user owns.
- REQ-003.b: The export contains no row that belongs to another user.
- REQ-004.a: Deletion does not start until the user confirms it.
- REQ-004.b: After deletion completes, no live row holds the deleted user's id.
- REQ-004.c: After deletion completes, a stored Google token has been revoked at Google.
- REQ-005.a: User B cannot read, change or delete any row of user A through the API.
- REQ-005.b: A database query run with user B's identity returns zero rows of user A for every user table.
- REQ-006.a: The list shows one entry for each device that is signed in.
- REQ-006.b: After "sign out everywhere", a request using any earlier Sign-in Session is refused.
- REQ-007.a: Signing in, exporting and requesting deletion each add one audit log row.
- REQ-007.b: The database role used by the API cannot update or delete an audit log row.
- REQ-008.a: At 375px width every navigation target can be reached and no page scrolls sideways.
- REQ-008.b: The browser accepts the web app as installable.

## Edge cases

- EC-1: A sign-in token stays valid for up to 15 minutes after revocation, so the API must check that the Sign-in Session still exists and refuse a revoked one straight away.
- EC-2: Registering with an email that already has an account does not reveal that the account exists.
- EC-3: Google is unreachable during deletion: live rows are still deleted and the revoke is retried.

## Paths

- `apps/api/howsure/api/account.py` (planned)
- `apps/api/howsure/api/auth.py` (planned)
- `apps/api/howsure/flows/account.py` (planned)
- `apps/api/howsure/store/account.py` (planned)
- `apps/api/howsure/integrations/google_oauth.py` (planned)
- `apps/api/howsure/jobs/google_revoke.py` (planned)
- `apps/api/migrations/**` (planned)
- `apps/web/app/(auth)/**` (planned)
- `apps/web/app/settings/**` (planned)
- `apps/web/app/layout.tsx` (planned)
- `apps/web/app/manifest.ts` (planned)
- `apps/web/components/shell/**` (planned)
- `apps/web/proxy.ts` (planned)
- `apps/web/public/**` (planned)
- `apps/web/app/today/page.tsx` (planned)
- `apps/web/app/tasks/page.tsx` (planned)
- `apps/web/app/decisions/page.tsx` (planned)
- `apps/web/app/ledger/page.tsx` (planned)
- `tests/acceptance/test_account_and_access.py` (planned)

## Open questions

- none
