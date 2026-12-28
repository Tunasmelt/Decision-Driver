# Decisions

## ADR-001: Next.js and FastAPI, with Neon as the whole backend

- Date: 2026-12-23
- Status: accepted
- Context: The PRD proposed Supabase and left API hosting open. Neon now offers Postgres, sign-in, file storage, functions that run FastAPI, scheduled triggers and an AI gateway.
- Decision: Next.js on Vercel for the web, FastAPI on Neon Functions, and Neon for data, sign-in, files, jobs and AI access.
- Consequences: One platform and one bill, but moving away from Neon later would touch many parts. Two languages mean the API client is generated from OpenAPI. Secrets need our own encryption.

## ADR-002: All app data goes through FastAPI

- Date: 2026-12-23
- Status: accepted
- Context: The browser could read Neon directly, which would save endpoints.
- Decision: The browser uses Neon only for sign-in. FastAPI does every read and write, and row-level security stays on as a second lock.
- Consequences: Rules live in one place and a later mobile app can reuse the API. Every read needs an endpoint and takes one more network step.

## ADR-003: Calibration counts from the first answered Check-in

- Date: 2026-12-23
- Status: accepted
- Context: The PRD counted only `reviewed` Decisions. With a last Check-in at 90 days, nobody would see Calibration during an 8-week beta.
- Decision: A Decision counts from its first Outcome Rating, always using the latest one, and is marked "early" until it is `reviewed`. An unanswered last Check-in closes the Decision after 14 days. A Decision that was never rated is left out. Replacing a Decision asks for an Outcome Rating first, so a regretted choice still counts (added 2026-12-28).
- Consequences: Calibration can be tested in the beta, but early results may change as later Check-ins are answered.

## ADR-004: Confidence belongs to the user and is locked after deciding

- Date: 2026-12-23
- Status: accepted
- Context: Users may expect an AI confidence score, or want to correct their Confidence later.
- Decision: HowSure never shows an AI-made confidence or success probability. The chosen Option, Expected Outcome and Confidence cannot be changed after deciding, only annotated. A change of mind starts a new Decision that replaces the old one.
- Consequences: The record stays honest and Calibration means something. Typing mistakes cannot be corrected.

## ADR-005: The web app names its Sign-in Session on every API request

- Date: 2026-12-28
- Status: proposed
- Context: The API must refuse a revoked Sign-in Session at once, but Neon's token does not say which Sign-in Session it came from and Neon does not allow custom claims.
- Decision: Each request sends the token and an `X-Sign-In-Session` header. The API checks that this Sign-in Session exists and belongs to the token's user. The audit log stores a keyed hash of the user id, so it stays append-only while account deletion leaves no row with that id.
- Consequences: Signing out works straight away. Every request reads one extra row. Losing `AUDIT_HASH_KEY` makes old audit rows impossible to link to a user.
