---
name: retro
description: Orchestrator skill, run when a feature set closes. Reads session logs and rule hits, proposes checks and standards changes for the human to approve. Not after every session.
---

# Retro

*Plain version:* look back over the last feature set. Turn repeated mistakes into automatic checks, turn judgement calls into the standards file, and remove rules that never fire. The human approves every change.

## When
Only when the last feature in a phase reaches `accepted`, or when the human asks. Never at session end.

## Steps
1. `node .claude/harness/harness.mjs retro start` (opens read access to `.harness/sessions/`).
2. Read, in this order: `.harness/hits.jsonl` (rule firings), `.harness/sessions/*.tsv` since the last retro (columns: time, kind, run, what, result, detail; kinds: session, cli, worker, rule, bash), `docs/HANDOFF.md`, the `findings.md` and `diagnosis.md` files in `.harness/out/` since the last retro, and the CHANGELOG lines for the phase.
3. Group what you find into mistake *types*. Keep a type only if it happened **twice or more**, or once with real cost. Keep a finding only if it still holds in six months and would change what the next agent does.
4. Sort each kept type:

| Kind | Becomes | Strongest level first |
|---|---|---|
| Mechanical (a pattern code can detect) | A check | Architecture or types → lint rule → test → hook (`harness.config.json` pattern or ratchet). A rule sentence only if none of these can hold it |
| Judgement (taste, naming, structure) | One line in `docs/CODING_STANDARDS.md` | Read by `role-verifier` at review, never loaded into implementers |
| Setup or environment | One setup lesson | Symptom → root cause → fixing command |
| Rule that never fired | Retirement candidate | From `hits.jsonl`. Never retire a safety rule (branch, secrets, frozen, guarded, hard stops) |

5. Write `docs/reviews/retro-YYYY-MM-DD.md`: one table per kind (type · evidence count · proposed change · file it touches). No change is applied yet.
6. `node .claude/harness/harness.mjs retro done`.
7. Ask the human to approve each row. Apply only approved rows. A change to `.claude/` or `harness.config.json` is guarded, so give the human the exact edit to make.

## Never
Never write a lesson that says to ignore a failure. Never add a rule without its check (or an explicit `review` tag the human accepts). Never edit a frozen test.
