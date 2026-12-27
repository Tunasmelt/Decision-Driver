---
name: "slice-loop"
description: "Run a disciplined build loop in any repo: orient, take one slice, prove it with an external check, audit with a fresh reviewer, commit or PR, then the next slice. Use for 'run the loop', 'ralph', 'keep building', 'AFK build', or working through features, tickets or a PRD."
---

# Slice loop

One loop for any project: **orient → slice → prove → audit → deliver → close → next**. Files and git are the memory; your context is not. A slice is done only when something outside you says so: a test run, a type check, or a harness verdict. Your own opinion never counts.

*Plain version:* do one small piece, prove it works with a real check, have a fresh pair of eyes look at it, save it, write down where you are, repeat. Stop and ask the moment something is unclear.

## 0. Set up once per repo

If `.loop.json` is missing, find the answers yourself first (the docs, `package.json`, `pyproject.toml`, the CI config, `CLAUDE.md`), then confirm them with the user in one message and write the file:

```json
{
  "work_source": "harness | prd.json | tickets dir | issues label | plan file",
  "docs": ["paths the agent must read before each slice"],
  "checks": { "fast": "<typecheck + one test file>", "full": "<whole suite + lint>" },
  "delivery": "commit | pr-per-feature | pr-per-slice",
  "auto_merge": false,
  "freeze": "auto | human",
  "caps": { "slices_per_unit": 6, "audit_rounds": 2, "iterations": 20, "ci_fix_attempts": 2 },
  "progress": "docs/HANDOFF.md",
  "reviewer": "subagent | other-model"
}
```

The **work source** is the ordered list of units (features, stories, tickets) with a done flag. If the repo has none, stop. A loop needs a list; offer to write one first (for a Solo Harness project, `/solo-harness`).

### Work-source adapters

| Source | Next unit | Done flag | Prove with |
|---|---|---|---|
| **Solo Harness** (`.claude/harness/harness.mjs` exists) | `harness status`, then the first feature in `docs/PHASES.md` order that isn't `verified` | Harness state, written only by the CLI | `brief → record-red → freeze → brief feature-dev → verify` (see below) |
| `prd.json` / feature list | Highest-priority item with `passes: false` | `passes` | `checks.full` plus that item's acceptance criteria |
| Tickets with blocked-by links | Any ticket whose blockers are all done (the frontier) | Status line in the ticket | `checks.full` plus the ticket's criteria |
| Issues with a label | Oldest open labelled issue with no blocker | Closed by a merged PR | CI on the PR |
| A plan file | First unchecked task | Checkbox | `checks.full` |

## 1. Orient (every iteration, before touching code)

1. `pwd`, `git status`, `git log --oneline -15`.
2. Read the progress file, then the `docs` list, then the next unit's spec. Read only what the unit needs; never paste whole logs into context.
3. Run `checks.fast`. If it's red **before** you change anything, that is the slice: fix the baseline first, or stop if the cause isn't yours.
4. Use the project's own words. If the spec has a Terminology or glossary section, name things exactly as it does.

## 2. Pick one slice

A slice is the smallest change that one check can prove: one behaviour, end to end, through the public interface. It must fit comfortably in one context window. If a unit needs more than `caps.slices_per_unit` slices, it's too big: stop and propose a split.

Branch before editing: `feat/<unit-id>`, never `main`. For stacked PRs, branch from the previous unit's branch.

## 3. Prove it (red → green)

- **Red first.** Write or pick the failing test for this slice, run it, and check it fails for the right reason. A crash from a missing import is not red.
- **Green.** Write just enough code to pass. Run `checks.fast` while working and `checks.full` before calling the slice green.
- **Tests are evidence, not obstacles.** Never delete, skip, weaken or rewrite an existing test, snapshot or assertion to get green. Never edit check config, CI, hooks or lockfiles to get green. If a test looks wrong, stop: record it as an issue with your reasoning and let the human decide.
- **Solo Harness mapping:** acceptance tests are written by the `test-writer` worker, then `record-red`, then `freeze` (run it yourself if `freeze: auto`; stop and ask if `human`). Unit slices go through `feature-dev`, and `verify` is the only green that counts. Frozen tests are untouchable; an `invalid` state means stop and `restore`, never work around it. The loop ends a feature at `verified`; `accept` is always the human's.

**Solo Harness routing (this repo's copy):** audit = `harness brief <FEAT> verifier` → one worker with `role-verifier`. A red `verify` you can't explain in one look = `harness brief <FEAT> debugger` → `role-debugger`. A new feature, change request or bug report = `dig` first, then `analyze`. At feature-set close = `retro`. Verifier findings on a `verified` feature go back through `brief <FEAT> feature-dev`, then commit and `verify` again. After a feature verifies, run `regress`: it re-runs every earlier feature against the new code. A big file, log or search = `brief PROJECT reader "<question>"`. Append your progress note below the auto block in `docs/HANDOFF.md`. Run harness commands on their own, never chained or piped. If `accept`, `reopen-red`, `repair` or `unlock` is needed, the human gets a prompt: never look for a way round it.

Claim only what you ran. Label every claim `hypothesis`, `red-green` or `run-checked`, and quote the command and its result.

## 4. Audit (fresh eyes)

Once the unit is green, start a **reviewer with fresh context and read-only tools**: a subagent, or another model if `reviewer: other-model`. Give it only the diff (`git diff <base>...HEAD`), the unit spec and the coding standards file, not your reasoning. Two passes:

| Axis | Checks |
|---|---|
| Spec | Every acceptance line has a test that would fail without the change; edge cases covered; no scope beyond the unit; Terminology words used |
| Standards | Repo standards file first, then: dead code, leftover debug output, new `any` or ignored errors, secrets, comments covering for a workaround. If the diff touches UI, run `unslop-visuals` (and its `scan_slop.py`) |

Each finding becomes either a new slice (back to step 3) or an issue written into the unit's spec. After `caps.audit_rounds` rounds with findings still open, stop.

## 5. Deliver

| `delivery` | Do |
|---|---|
| `commit` | One commit per slice: `<unit-id>: <what>`, with the check output summarised in the body |
| `pr-per-feature` | When the unit is green and audited: push, `gh pr create` (body: what changed, spec lines covered, check results, open issues), wait for checks with `gh pr checks --watch`. On a red check: read the failed run log, fix in a new commit, push, wait again, up to `caps.ci_fix_attempts` |
| `pr-per-slice` | The same, but per slice, stacked on the previous slice's branch |

Merge only if `auto_merge: true` **and** every check passed **and** no review is pending. Otherwise leave the PR open and move on to the next unit that doesn't depend on it.

## 6. Close the iteration

1. **Append** to the progress file (append, never rewrite): date, unit, slice, result, the commands that proved it, and the next step.
2. Update the unit's done flag, but only through its owner. For the harness that's the CLI; never hand-edit its state.
3. Commit the bookkeeping.
4. If this iteration hit the same kind of mistake a second time, write a one-line lesson and propose a check that would catch it (a lint rule, test or hook). Propose it; don't install it.
5. Go back to step 1. When nothing is left, write `<loop>DONE</loop>` with a summary table and stop.

## Stop and ask, instead of guessing

Write a `BLOCKED:` entry in the progress file, print `<loop>BLOCKED: reason</loop>`, and stop when:

- the spec is ambiguous, or two spec lines conflict
- a test or acceptance line looks wrong
- the same check fails twice for the same reason after two different fixes
- a check can't run (missing tool, missing secret, network)
- the fix needs files outside the unit's paths, a dependency change, a migration on shared data, or anything destructive
- any cap is reached

## Always

- Never push to `main`, force-push, `reset --hard`, or delete branches or data.
- Never bypass hooks or permissions (`--no-verify`, disabling a guard).
- Keep context lean: one subagent per heavy read or search, and save big outputs to a file and read only the relevant part.
- Report each iteration in one table: unit, slice, check result, audit result, delivery.

## Running it unattended

In-session, run iterations back to back and start a fresh subagent per slice. For overnight runs, offer to write `scripts/loop.sh`: a `for` loop up to `caps.iterations` that calls `claude -p "/slice-loop one iteration"`, logs each run to `.loop/logs/`, and exits on `<loop>DONE` or `<loop>BLOCKED`. Recommend running it in a container or VM, with GitHub access limited to the repo, and stopping on the first BLOCKED.