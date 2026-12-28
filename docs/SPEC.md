# HowSure: specification

## Intent

HowSure helps a person choose what to do next, make real decisions, and learn how good their judgement is. It drafts a Daily Plan from their Tasks and calendar, lays out the Options when they face a choice, and later asks how the choice turned out. Over time it shows whether "80% sure" really means 80%. Planner features exist to support that loop: capture, analyse, decide, act, check in, calibrate. It serves founders and freelancers, managers, and people who feel overwhelmed by planning.

## Tech stack

| Layer | Choice |
|---|---|
| Web | Next.js (App Router), TypeScript, Tailwind, shadcn/ui; hosted on Vercel |
| API, AI and jobs | FastAPI, typed with Pydantic, on Neon Functions (Python 3.14); jobs start from Neon scheduled triggers |
| Database | Neon Postgres with row-level security and pgvector |
| Sign-in | Neon Managed Better Auth |
| Files | Neon Object Storage, private bucket |
| AI | Gemini through Neon AI Gateway: `gemini-3-5-flash-lite` for small jobs, `gemini-4-neon` for decision analysis; set in config |
| Email | Resend |
| Region | Frankfurt (`aws-eu-central-1`) |

## Terminology

| Term | Meaning | Not to be confused with |
|---|---|---|
| Task | A to-do item with optional due date, estimate, Priority and category | Next Steps |
| Subtask | A Task inside another Task, one level deep | A blocked Task |
| Priority | How important a Task is, from 1 (highest) to 4. "P1" is only quick-add shorthand | Phase |
| Daily Plan | The ordered Tasks and Time Blocks for one user and one date | Next Steps, Tier |
| Top 3 | The three most important items of a Daily Plan | Daily Goal |
| Next Action | The one thing recommended right now, with a reason | Next Steps |
| Time Block | A slot reserved for a Task inside HowSure | Calendar Event |
| Calendar Event | An entry read from the user's Google Calendar | Time Block |
| Decision | A choice the user faces, with objective, Options, Criteria, deadline and status | Quick Compare |
| Quick Compare | A light Decision without Criteria or Confidence, status `quick` | Decision |
| Option | One alternative within a Decision | n/a |
| Criterion | A factor the user cares about, with a weight from 1 to 5 | Option |
| Scoring Matrix | The grid of Options and Criteria with a 1 to 5 score in each cell | Calibration |
| Option Score | The weighted result for one Option, 0 to 100, computed in code | Confidence |
| Confidence | The user's own stated chance, 0 to 100%, that the choice turns out well | Option Score |
| Expected Outcome | What the user predicts will happen, written when deciding | Outcome Rating |
| Pre-mortem | Stories of how the chosen Option could go badly | Check-in |
| Next Steps | The Tasks that carry out a Decision | Daily Plan, Next Action |
| Check-in | A scheduled question about how a Decision turned out | Evening Review |
| Outcome Rating | The user's 1 to 5 rating at a Check-in or when replacing a Decision; 4 or 5 is a success | Option Score |
| Calibration | How well stated Confidence matched outcomes: Brier score and buckets | Scoring Matrix |
| Ledger | The history of all Decisions with their outcomes | Audit log |
| Insight | An AI-worded observation that cites the user's own Decisions | Calibration |
| Evening Review | The end-of-day wrap-up | Check-in |
| Daily Goal | One of up to 3 results the user wants today | Goal |
| Goal | A longer aim, from a week to a year (Phase 2) | Daily Goal |
| Focus Session | One run of the focus timer on a Task | Sign-in Session |
| Sign-in Session | One signed-in device or browser | Focus Session |
| Tier | Free or Premium (Phase 2) | Daily Plan |
| Phase | A stage of building HowSure | Priority |

Decision statuses: `open`, `decided`, `reviewed`, `quick`, `archived`.

## Features

| ID | Feature | REQs | Release |
|---|---|---|---|
| FEAT-001 | Account and access | REQ-001 to REQ-008 | Beta |
| FEAT-002 | Core tasks | REQ-009 to REQ-012 | Beta |
| FEAT-003 | Decision workspace | REQ-013 to REQ-018 | Beta |
| FEAT-004 | Decide and Check-in | REQ-019 to REQ-023 | Beta |
| FEAT-005 | Daily Plan and Today | REQ-024 to REQ-027 | Beta |
| FEAT-006 | Google Calendar | REQ-028 to REQ-034 | Beta |
| FEAT-007 | Ledger and Calibration | REQ-035 to REQ-037 | After beta starts |
| FEAT-008 | Decision extras | REQ-038 to REQ-041 | After beta starts |
| FEAT-009 | Task extras | REQ-042 to REQ-047 | After beta starts |
| FEAT-010 | Focus and Daily Goals | REQ-048 to REQ-050 | After beta starts |
| FEAT-011 | AI chat and search | REQ-051 to REQ-052 | After beta starts |
| FEAT-012 | Personalisation and notifications | REQ-053 to REQ-058 | After beta starts |

Each REQ names the PRD ID it came from.

## Non-goals

- No action outside HowSure without the user's approval. Phase 1 writes nothing to Google.
- No reading of the user's Gmail inbox.
- No bank linking or automatic expense import.
- No medical, financial, legal or mental-health advice.
- No AI-made confidence score or success probability. Any number is computed in code from user data, or labelled "AI estimate".
- No purchases or payments made by AI.
- Not in Phase 1: Arabic and right-to-left layout (text is kept ready to translate), billing, native apps, offline use, voice.
