# FEAT-009: Task extras

Phase 1 (after beta starts)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-042 | A Task can repeat daily, on weekdays, weekly on chosen days or monthly on a date. (PRD: REQ-TASK-003) | COMP-06 |
| REQ-043 | A user can attach files of up to 10 MB to a Task, kept in a private bucket. (PRD: REQ-TASK-005) | COMP-09 |
| REQ-044 | Tasks can be viewed as a list, a kanban board by status and a calendar by due date. (PRD: REQ-TASK-006) | COMP-01 |
| REQ-045 | Quick add turns a typed sentence into Task fields and shows a preview before saving. (PRD: REQ-TASK-007) | COMP-08 |
| REQ-046 | AI can break a Task into 3 to 7 Subtasks with estimates. (PRD: REQ-TASK-008) | COMP-08 |
| REQ-047 | AI suggests an estimate for a Task that has none. (PRD: REQ-TASK-009) | COMP-08 |

## Acceptance

- REQ-042.a: Completing a repeating Task creates the next one with the correct due date.
- REQ-042.b: If a repeating Task is not completed, the next one appears when its period starts, without duplicates.
- REQ-043.a: The owner can download an attachment through a short-lived link, and the link stops working once it expires.
- REQ-043.b: Another user cannot get a download link for the attachment.
- REQ-043.c: A file over 10 MB is rejected with a message.
- REQ-044.a: Switching views keeps the active filters and shows the same Tasks.
- REQ-044.b: Moving a card to another kanban column changes the Task's status.
- REQ-045.a: "Call bank tomorrow 3pm 15m P1 #finance" previews as title "Call bank", due tomorrow 15:00 in the user's time zone, 15 minutes, Priority 1, category finance.
- REQ-045.b: Nothing is saved until the user confirms the preview.
- REQ-046.a: The suggested Subtasks can be edited, and none is saved until the user accepts.
- REQ-047.a: A suggested estimate is labelled "AI estimate", and the label goes away when the user enters their own.

## Edge cases

- EC-1: A monthly Task on the 31st falls on the last day of shorter months.
- EC-2: AI is unavailable: quick add still reads dates, times, estimate, Priority and category, and keeps the remaining text as the title.
- EC-3: Deleting a Task also deletes its stored files.

## Paths

- `apps/api/howsure/domain/recurrence.py` (planned)
- `apps/api/howsure/domain/quick_add.py` (planned)
- `apps/api/howsure/flows/task_ai.py` (planned)
- `apps/api/howsure/integrations/files.py` (planned)
- `apps/api/migrations/**` (planned)
- `prompts/quick-add/v1.md` (planned)
- `prompts/task-breakdown/v1.md` (planned)
- `apps/web/app/tasks/board/**` (planned)
- `tests/acceptance/test_task_extras.py` (planned)

## Open questions

- none
