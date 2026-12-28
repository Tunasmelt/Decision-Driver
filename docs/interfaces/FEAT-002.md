# FEAT-002: agreed interface

What the tests call and the code provides. It adds no requirement: the feature file decides what is right. Sign-in headers, errors, colours and layout follow `FEAT-001.md`.

## API, under `/v1`

| Call | Result |
|---|---|
| `GET /tasks?show=open` | The Tasks that are `todo` or `doing`, in ranking order. `open` is the default. `done` and `dropped` list those instead, the last one finished first. Subtasks come inside their parent, never on their own |
| `POST /tasks` | 201 and the Task. Body: `title`, and any other field below. `parent_id` makes it a Subtask |
| `GET /tasks/{id}` | The Task. Also works for a Subtask |
| `PATCH /tasks/{id}` | The changed Task. Only the fields sent change. `null` clears one. `parent_id` can't change |
| `DELETE /tasks/{id}` | 204. Its Subtasks and its blocking links go too |

A Task:

| Field | Value |
|---|---|
| `id`, `created_at`, `parent_id` | set by the API, `parent_id` is null unless it is a Subtask |
| `title` | text, not empty |
| `notes` | markdown, null if none |
| `due_date`, `due_time` | `"2026-12-30"`, `"15:00"`, both in the user's time zone. Either null. A time needs a date |
| `estimate_minutes` | whole number above 0, or null |
| `priority` | 1 to 4, or null |
| `category` | free text, or null |
| `status` | `todo`, `doing`, `done`, `dropped` |
| `pinned` | true or false |
| `blocked_by` | in answers, a list of `{id, title, status}`. In requests, the full list of ids |
| `blocked` | true while any Task in `blocked_by` is `todo` or `doing` |
| `subtasks` | list of `{id, title, status}`, oldest first |

- 422 with `detail` as a readable sentence: no title, a time without a date, a Subtask of a Subtask, a dependency that forms a cycle (a Task that blocks itself is one), an unknown id in `parent_id` or `blocked_by`. Nothing is saved.
- 404 for an id that doesn't exist or belongs to someone else.

## Ranking

`howsure.domain.ranking`, pure code:

- `RankedTask`: a frozen dataclass with `id`, `blocked`, `pinned`, `due_date: date | None`, `due_time: time | None`, `estimate_minutes`, `priority`, `created_at`. Due values are in the user's time zone.
- `rank(tasks: Iterable[RankedTask], *, now: datetime, free_minutes: int) -> list[RankedTask]`. `now` is aware and in the user's time zone.
- Overdue: the date has passed, or it is due today at a time that has passed. "Next 7 days" is tomorrow up to today plus 7.
- `free_minutes`: from now to the end of today's working hours, 0 outside them. FEAT-006 takes Calendar Events out of it.
- Tasks that are equal on all eight lines are ordered by `id`.

## Database

- `tasks` gets the columns above. A due date without a time is a plain date. With a time it is stored as one moment, in UTC.
- `task_blockers`: which Task blocks which.

## Web

| Page | Names |
|---|---|
| `/tasks` | Link "New Task". A list named "Tasks", one item per Task: a link with its title, a checkbox "Complete <title>", a button "Pin <title>" or "Unpin <title>", and the text "Blocked" and "2/3 done" where they apply. A list named "Show" with the links "Open", "Done", "Dropped" |
| `/tasks/new` | "Title", "Notes", "Due date", "Due time", "Estimate (minutes)", "Priority" (select: None, 1, 2, 3, 4), "Category", "Status" (select: To do, Doing, Done, Dropped), "Blocked by" (select of open Tasks, with a button "Add" that adds the chosen one, so that arrow keys never add any; Save also adds one that is chosen but not added yet; each added one has a button "Remove <title>"), button "Save". Then `/tasks` |
| `/tasks/<id>/edit` | The same form, filled in. Then `/tasks/<id>` |
| `/tasks/<id>` | Heading with the title, the values that are set, notes shown as formatted markdown. "Blocked by" with the Tasks. A list named "Subtasks" with a checkbox "Complete <title>" each, the text "2/3 done", a field "New Subtask" and a button "Add Subtask". A Subtask's page has no such part. Link "Edit", buttons "Drop" and "Delete" |
| Delete | A dialog that says how many Subtasks go too ("This also deletes 3 Subtasks."), button "Delete Task". Then `/tasks` |

- Notes are rendered with `react-markdown`, which shows no raw HTML. Images are not loaded.
- `<nav>` stays the one main navigation, so "Show" is a plain list of links.
