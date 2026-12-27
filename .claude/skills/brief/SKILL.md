---
name: brief
description: Build and check a worker packet for one job (a feature role, or a read-only lookup), then start exactly one worker with it.
---
1. Run, on its own (no `cd`, chaining or pipes): `node .claude/harness/harness.mjs brief <FEAT> <role> "<goal>"`. Roles: `test-writer`, `feature-dev`, `verifier`, `debugger`. For a lookup: `brief PROJECT reader "<question>"`.
2. If it's refused, fix what it names (usually the feature file). Never edit the packet.
3. Start one Agent with the prompt: "Your packet is in your context. Read the role skill it names, then do the job. Return return.v1 only." Any subagent type that has the packet's tools works, for example `general-purpose`. Run it in the foreground.
4. Read `.harness/out/<run-id>/return.json` and only the evidence you need. Never paste raw output into chat.
5. `needs-red-reopen` or `blocked` goes to the human in one line. Don't work around it.

If the spawn was declined or failed, start the Agent again: the packet is still waiting. If a worker died, its lock frees itself after 30 quiet minutes, or run `unlock`.

Adapted in part from pstack worker.md (MIT, cursor/plugins rev 41e4009).
