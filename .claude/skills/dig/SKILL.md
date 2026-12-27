---
name: dig
description: Solo Harness project procedure for dig. Scope a new feature, change request or bug report against this project's spec before anything is briefed; ends in a draft feature file or ISS line, never code.
---

# Dig (Solo Harness project procedure)

*Plain version:* before anything new gets built, check it is worth building, for whom, and what it would break. Write it as a feature file the harness can check.

**Why it comes first:** every later step proves the code matches the spec. None of them asks whether the spec is right. A wrong acceptance line gets locked, built and verified, all green. This is the last cheap place to catch it.

## Read first (only what the question needs)
| File | For |
|---|---|
| `docs/SPEC.md` | Intent, Terminology, non-goals. Use only Terminology words |
| `docs/ARCHITECTURE.md` | COMP table and allowed imports: where the change would land |
| `docs/DECISIONS.md` | ADRs the change must respect or supersede |
| `docs/features/FEAT-*.md` | Overlap with existing features and their acceptance lines |
| `node .claude/harness/harness.mjs status` | What is frozen, verified or accepted |

## Rules
- **The proposed solution is a candidate.** Find the outcome behind it first. Ask what happened the last time the problem came up.
- **Check who is missing.** Name who asks, who benefits and who takes on the work. Say whose experience is unknown and how it could change the scope.
- **Match evidence to the claim.** Code and docs show what is feasible. Only real use shows what people need. Label assumptions as assumptions.
- **Look up facts yourself, ask for decisions.** Give each question a recommended answer.
- **Settled stays settled.** A locked acceptance line is a settled requirement. Changing one needs `reopen-red` plus the human's confirmation. Say so and stop. Never edit a frozen test or quietly reword a verified line.
- **Non-goals block.** If the request touches a non-goal or contradicts an ADR, name it and ask one question: drop it, or change the spec (new ADR).
- **New words go to Terminology first.** If the request brings a term that isn't in SPEC.md, propose the term, its meaning and the near-synonym not to use, before using it.
- **A bug is an ISS, not a feature.** Reproduce it or trace it to a line. Then the output is one `- ISS-NNN: <observable symptom>` line on the owning feature, plus the acceptance IDs it breaks (for `reopen-red --broken`).
- **Simpler route check.** Compare with the smallest change that would satisfy the person asking, including "no change".

## Close
1. Recommend a scope in a few lines: who benefits, what it costs, what would change the choice.
2. Wait for the human's yes.
3. Write `docs/features/FEAT-NNN.md` from the template (next free number; REQ numbers unique project-wide; a few acceptance lines per REQ; edge cases; Paths with `(planned)`; Open questions `- none` or none naming an acceptance ID), or append the ISS line.
4. Run `node .claude/harness/harness.mjs analyze` and fix the docs until it is clean.
5. Stop. Building starts with `/slice-loop` or `harness brief <FEAT> test-writer`.
