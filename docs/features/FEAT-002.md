# FEAT-002: Core tasks

Phase 1 (beta)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-009 | A user can create, edit, complete, drop and delete a Task with title, markdown notes, due date and time, estimate in minutes, Priority, category and status (todo, doing, done, dropped). (PRD: REQ-TASK-001) | COMP-05 |
| REQ-010 | A Task can have Subtasks, one level deep. (PRD: REQ-TASK-002) | COMP-05 |
| REQ-011 | A Task can be blocked by other Tasks. (PRD: REQ-TASK-004) | COMP-05 |
| REQ-012 | Tasks are ranked by the fixed ranking rule in ARCHITECTURE.md, without AI, and a user can pin a Task to move it up. (PRD: REQ-TASK-010) | COMP-06 |

## Acceptance

- REQ-009.a: A Task saved with every field returns the same values when it is opened again.
- REQ-009.b: Done Tasks are hidden from the default list and appear when the done filter is on.
- REQ-009.c: A Task without a title is rejected with a message.
- REQ-010.a: A Task with 3 Subtasks of which 2 are done shows "2/3 done".
- REQ-010.b: Completing every Subtask leaves the parent Task's status unchanged.
- REQ-010.c: Adding a Subtask to a Subtask is rejected.
- REQ-011.a: A Task is shown as blocked until every Task that blocks it is done or dropped.
- REQ-011.b: A dependency that would form a cycle is rejected and nothing is saved.
- REQ-012.a: Pinning an unblocked Task moves it above every unpinned one, and unpinning puts it back.
- REQ-012.b: For the ranking fixture, Tasks come back in exactly the documented order.
- REQ-012.c: Ranking the same Tasks twice at the same moment gives the same order.

## Edge cases

- EC-1: Deleting a Task that blocks another unblocks the other Task.
- EC-2: Deleting a Task with Subtasks also deletes its Subtasks, after a confirmation that names how many.
- EC-3: A Task with no due date and no estimate still gets a place in the ranking.

## Paths

- `apps/api/howsure/api/tasks.py` (planned)
- `apps/api/howsure/flows/tasks.py` (planned)
- `apps/api/howsure/domain/ranking.py` (planned)
- `apps/api/howsure/store/tasks.py` (planned)
- `apps/api/migrations/**` (planned)
- `apps/web/app/tasks/**` (planned)
- `tests/acceptance/test_core_tasks.py` (planned)

## Open questions

- none
