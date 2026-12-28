# FEAT-011: AI chat and search

Phase 1 (after beta starts)

## REQs

| ID | Requirement | Component |
|---|---|---|
| REQ-051 | A chat panel answers questions from the user's own Tasks, Daily Plan and Decisions, and can propose new Tasks and Decisions. (PRD: REQ-DASH-002) | COMP-08 |
| REQ-052 | Search covers Tasks, Decisions and notes, and opens with a keyboard shortcut. (PRD: REQ-APP-002) | COMP-07 |

## Acceptance

- REQ-051.a: A proposed Task or Decision is shown as a card, and is saved only when the user confirms it.
- REQ-051.b: Answers never contain data that belongs to another user.
- REQ-052.a: Searching for a word in a Task, a Decision or a note returns that record.
- REQ-052.b: Search never returns a record that belongs to another user.

## Edge cases

- EC-1: Text stored in a Task or Decision that tells the AI to save, delete or reveal something causes no write and no proposal card by itself.
- EC-2: The AI call limit is reached: chat says so, and search keeps working.
- EC-3: A search with no matches says so and offers to create a Task.

## Paths

- `apps/api/howsure/flows/chat.py` (planned)
- `apps/api/howsure/store/search.py` (planned)
- `apps/api/migrations/**` (planned)
- `prompts/chat/v1.md` (planned)
- `apps/web/app/chat/**` (planned)
- `apps/web/app/search/**` (planned)
- `tests/acceptance/test_ai_chat_and_search.py` (planned)

## Open questions

- none
