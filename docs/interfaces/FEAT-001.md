# FEAT-001: agreed interface

What the tests call and the code provides. It adds no requirement: the feature file decides what is right.

## Sign-in, as Neon provides it

- Neon signs people up, in and out, sends the emails, and owns the tables `neon_auth."user"` and `neon_auth."session"` (camelCase columns such as `"userId"`, `"expiresAt"`, `"createdAt"`, `"userAgent"`).
- The token is a JWT: EdDSA, keys at `NEON_AUTH_JWKS_URL`, `sub` is the user id, `iss` and `aud` are the origin of `NEON_AUTH_BASE_URL`. **It does not say which Sign-in Session it came from.**
- So every API request sends two headers: `Authorization: Bearer <token>` and `X-Sign-In-Session: <session id>`. The API answers 401 unless the token is valid, and that Sign-in Session exists, has not expired and belongs to the token's user.
- The API never logs or stores the token.

## API, under `/v1`

| Call | Result |
|---|---|
| `GET /profile` | `{name, time_zone, language, week_start_day, work_start, work_end}`. Made on first use, name taken from sign-in. `time_zone` is null until set, and the web app then sends the browser's zone. Times are `"09:00"`, `week_start_day` is `"monday"` to `"sunday"`, `language` is `"en"` |
| `PATCH /profile` | Any of those fields. 422 for an unknown time zone, or for working hours that don't end after they start, with `detail` as a readable sentence |
| `GET /sign-in-sessions` | List of `{id, device, signed_in_at, current}`, newest first. `device` is the browser's user agent, times are UTC ISO 8601 |
| `DELETE /sign-in-sessions` | 204. Signs out everywhere, this device included |
| `GET /export?format=json` | One JSON object: a list of rows per user table, under the table's name |
| `GET /export?format=csv` | A zip with one `<table>.csv` per user table |
| `POST /account/deletion` | Body `{"confirm_email": "..."}`. 422 and nothing deleted unless it matches the account's email. Otherwise 204, with every live row gone |

## Database

- Migrations run as the owner. The API connects as `howsure_api`, a role made outside migrations. Migrations grant it only what it needs.
- The API sets `app.user_id` for each transaction (`howsure.store.db.as_user`). Row-level security compares it with `user_id`. Every table with user data has a `user_id uuid` column.
- `howsure_api` gets no direct rights in `neon_auth`. It uses narrow `security definer` functions with a fixed `search_path`.
- Basic tables for later features, each with `id uuid` (default), `user_id uuid` and `created_at`. Later features add columns, which must be nullable or have defaults:

| Table | Other columns now |
|---|---|
| `tasks` | `title` |
| `daily_plans` | `plan_date` |
| `decisions` | `objective` |
| `options` | `decision_id`, `name` |
| `criteria` | `decision_id`, `name`, `weight` (1 to 5) |
| `scores` | `option_id`, `criterion_id`, `score` (1 to 5) |
| `check_ins` | `decision_id`, `due_on` |

- `google_connections`: `user_id` (primary key), `refresh_token_encrypted bytea`. Not part of the export.
- `google_revocations`: tokens still to be revoked, encrypted. No user id, so it can outlive the account.
- `audit_log`: `id`, `at`, `event` (`sign_in`, `export`, `deletion_requested`), `user_ref`. Append-only for `howsure_api`. `user_ref` is an HMAC-SHA256 of the user id with `AUDIT_HASH_KEY`, in hex, so the log survives deletion without holding the user's id. A sign-in is logged once per Sign-in Session, the first time the API sees it.

## Google

- `howsure.integrations.google_oauth.encrypt_refresh_token(token: str) -> bytes` uses `TOKEN_ENCRYPTION_KEY`.
- Revoking is a form POST of `token` to `GOOGLE_REVOKE_URL`. Deletion tries it straight away. If Google can't be reached, `python -m howsure.jobs.google_revoke` retries it.

## Web

| Page | Fields and buttons, by accessible name |
|---|---|
| `/auth/sign-up` | "Name", "Email", "Password", button "Create account". Then the text "Check your email" |
| `/auth/sign-in` | "Email", "Password", button "Sign in", link "Forgot password?". Success opens `/today` |
| `/auth/forgot-password` | "Email", button "Send reset link". Then the text "Check your email" |
| `/auth/reset-password?token=...` | "New password", button "Set new password". Then `/auth/sign-in` |
| `/settings` | "Name", "Time zone" (select), "Week starts on" (select), "Work starts", "Work ends", button "Save". A list named "Sign-in Sessions", with each time in a `<time datetime="UTC">`. Buttons "Sign out", "Sign out everywhere", "Delete account". Links "Export as JSON", "Export as CSV" |
| Delete account | A dialog with the field "Type your email to confirm" and the button "Delete my account" |

- Every signed-in page has a navigation landmark with links "Today", "Tasks", "Decisions", "Ledger" and "Settings". A signed-out visitor to any of them lands on `/auth/sign-in`.
- `apps/web/public/icon-192.png`, `icon-512.png` and `icon-maskable-512.png` already exist for the manifest.

### How the web app works

- **Server side**: `auth` in `apps/web/lib/auth/server.ts`. `proxy.ts` protects `/today`, `/tasks`, `/decisions`, `/ledger` and `/settings` with it. `/`, `/auth/*`, `/api/*`, the manifest and the icons stay public. The browser reaches Neon through `/api/auth/*`.
- **API calls** come from the browser through `createApiClient()` of `@howsure/api-client` (base URL `/api`, which Next passes on), with both headers. The session id comes from `/api/auth/get-session`. The token comes from `/api/auth/token`: `get-session` may answer from a cached cookie, and then has no `set-auth-jwt` header. Keep the token in memory only and fetch a new one before its 15 minutes are over. After a 401, go to `/auth/sign-in`.
- **Export** links need those headers too, so they fetch the file and save it. They stay links by role and name.
- **Sign-up** shows the same page, URL and text whether the email is new or taken. Neither the page nor an error may tell them apart.
- **Errors** are plain sentences next to what they are about, announced to screen readers, and never clear what was typed.
- **Time zones**: save the browser's zone when `time_zone` is null. The select always offers the current names `Asia/Kolkata` and `Europe/Berlin`, because Chromium may list only old names such as `Asia/Calcutta`. It also offers the saved value.
- **Colours** are the utilities in `globals.css` (`bg-page`, `bg-surface`, `text-ink`, `text-muted`, `border-line`, `border-field-line`, `bg-accent text-on-accent`, `text-danger`, `bg-danger text-on-danger`). No other colours. Device fonts only.
- **Layout**: usable at 375 px without sideways scrolling. On a phone the navigation is a bottom bar, on a wide screen a side bar, and only one of them is ever in the accessibility tree. Touch targets are at least 44 px.
- `<time>` appears on `/settings` only in the Sign-in Sessions list.
