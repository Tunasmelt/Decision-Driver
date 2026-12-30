# Security: threat model

Draft from FEAT-001, 2026-12-28. Reviewed before the beta (PHASES.md). Status says what exists today: **tested** by a named acceptance test, **built** but not proven by one, **planned** in a feature, or **open**, with nothing covering it yet.

## What we protect

| Asset | Where it lives |
|---|---|
| Decisions, Tasks, Check-ins and other user data | Postgres `public` tables with `user_id` |
| Passwords, Sign-in Sessions, email addresses | Neon's `neon_auth` tables |
| Google refresh tokens | `google_connections`, `google_revocations`, encrypted |
| Keys: `TOKEN_ENCRYPTION_KEY`, `AUDIT_HASH_KEY`, `NEON_AUTH_COOKIE_SECRET`, database passwords | Hosting environment only |
| AI budget: 30 calls a day and $3 a month per user | Counted in `ai_calls`, enforced by the API |

## Where trust changes

1. Browser to web app and API. Nothing from the browser is believed without the sign-in check.
2. API to Postgres. The API's role cannot bypass row-level security.
3. API to Neon, Google, the AI model and the email service. Their answers are data.
4. Email link to the API. Whoever holds the link acts as the user for one Check-in.

## Sign-in

| Threat | Defence | Status |
|---|---|---|
| Forged or altered token | EdDSA signature, issuer, audience and expiry checked against Neon's public keys | built, unit tests |
| Token used after signing out, for up to 15 minutes | Every request also checks that the Sign-in Session still exists and is the token owner's (ADR-005) | tested, FEAT-001 EC-1 |
| Learning who has an account through sign-up | The same page and text for a new and a taken email | tested, FEAT-001 EC-2 |
| Learning who has an account through timing or Neon's own answers | Neon's behaviour, not ours | open |
| Password guessing | Neon's rate limits. Not checked on the real service | open |
| Script in the page steals the token | The token stays in memory, the sign-in cookie is HttpOnly. No Content-Security-Policy yet | open |
| Neon's own `delete-user` call removes the sign-in but leaves the user's data and Google token | The web app passes on only the sign-in calls it uses | built, unit tests |
| A password reset leaves a thief's device signed in | Depends on Neon's setting. Not checked on the real service | open |
| Another site makes a signed-in request | The API reads headers, never cookies | built |

## Row-level security

| Threat | Defence | Status |
|---|---|---|
| A query forgets its user filter | Row-level security on every user table, enabled and forced, fails closed when no user is set | built. FEAT-001 REQ-005.b tests that it is enabled and that one user can't read another's rows |
| A later table is added without it | The rules at the top of `0001_account.sql`. A check that fails on such a table is not there yet | open |
| A row points at another user's row | Foreign keys between user tables include `user_id` | built |
| One request sees the previous one's user | `app.user_id` is set per transaction and ends with it | built |
| The API reads sign-in tables | No direct rights. Five `security definer` functions with a fixed `search_path` act only on the current user | built |
| The migration owner's password leaks | It bypasses all of this, so the API never gets it | built. Its storage is decided at deployment |

## Google tokens

| Threat | Defence | Status |
|---|---|---|
| Database copy leaks | AES-256-GCM with a key that is never in the database | built |
| A token moved to another user's row still decrypts | The user id is not bound to the ciphertext | open, decide in FEAT-006 |
| Token shows up in an answer, a log or an export | Left out of the export. Failures log only the kind of error | built, to be tested by FEAT-006 REQ-032.b |
| Account is deleted while Google is down | The encrypted token waits in `google_revocations` and a job retries it | tested, FEAT-001 EC-3. **Open:** nothing starts the job yet. Its Neon scheduled trigger has to exist before the beta |
| The API's role reads the revocation queue | `google_revocations` has no owner, so no row-level security. Its tokens are encrypted | accepted for the beta |
| Key has to be replaced | Stored values carry no key version | open, decide in FEAT-006 |
| More access than needed | Read-only calendar scope, asked for only on connecting | planned, FEAT-006 REQ-028.b |

## Prompt injection

| Threat | Defence | Status |
|---|---|---|
| Text in a Decision tells the AI what to do | User text goes only into the user's turn as JSON, never into the instructions. The answer must have the agreed shape | tested, FEAT-003 EC-5, with a stand-in for the AI. Evals with injections exist, not yet run on the real AI service |
| A Calendar Event title or email tells the AI what to do | Such text is passed as marked data, never as instructions | planned, FEAT-006 EC-5 |
| The AI's answer changes user data | Answers are structured and validated. Suggested Criteria are saved only when accepted. An analysis is saved at once: its scores are marked "AI estimate", and it never replaces what the user edited or filled in | tested, FEAT-003 REQ-015.a, REQ-016.c, REQ-017.c. Planned, FEAT-006 |
| The AI's answer carries a script or a link that leaks data | Shown as plain text, no Markdown, HTML, links or remote images | built, FEAT-003 |
| One user's data reaches another's prompt | Prompts are built only from rows read as that user | built, FEAT-003 |
| Someone burns the AI budget | Server-side limits per user. Each call is counted at its highest cost before it is sent, one after the other | tested, FEAT-003 EC-4 |

## Check-in links

An answer from the email link is saved without signing in (FEAT-004 REQ-021.a), so the link is the credential.

| Threat | Defence | Status |
|---|---|---|
| Guessing a link | At least 128 random bits, only a hash is stored | to build in FEAT-004 |
| A forwarded or leaked link | Works for its own Check-in only | planned, FEAT-004 REQ-021.c |
| A mail scanner opens the link and answers | Opening it changes nothing. Only submitting an answer uses it up | planned, FEAT-004 EC-1 |
| The link leaks through `Referer` or logs | `Referrer-Policy: no-referrer` on that page, and the secret stays out of logs | to build in FEAT-004 |
| The link outlives its use | Refused after 14 days or once an answer was submitted. Account deletion removes it | planned, FEAT-004 REQ-021.b |

The unsubscribe link also works without signing in (REQ-023.c). It gets its own secret, which can only turn off one type of email.

## Accepted for the beta

- Neon's restore history and AI abuse checks keep data for a while after deletion. The privacy policy, still to be written, must say so.
- `AUDIT_HASH_KEY` turns a known user id into its audit rows. Whoever holds the key can link them.

## Not covered yet

File uploads, AI chat and Google sign-in, before public launch (PHASES.md).
