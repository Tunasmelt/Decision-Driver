# FEAT-003: agreed interface

What the tests call and the code provides. It adds no requirement: the feature file decides what is right. Sign-in headers, errors, colours and layout follow `FEAT-001.md`.

## API, under `/v1`

Every call that changes something answers with the whole Decision, so the result is always up to date.

| Call | Result |
|---|---|
| `GET /decisions` | All Decisions, newest first, each with the fields up to `created_at` below |
| `POST /decisions` | 201. Body: `title`, `objective`, and any of `deadline`, `category`, `importance`, `reversibility` |
| `GET /decisions/{id}` | The Decision |
| `PATCH /decisions/{id}` | Changes the fields sent. `null` clears an optional one. `wait_option` switches "do nothing / wait" on or off |
| `POST /decisions/{id}/options` | 201. Body: `name`, and any of `description`, `rough_cost`, `rough_time` (free text) |
| `PATCH`, `DELETE /decisions/{id}/options/{option_id}` | Changes or deletes an Option. "Do nothing / wait" can be changed, but not deleted: 422 |
| `POST /decisions/{id}/criteria` | 201. Body: `name`, `weight` 1 to 5 (3 if left out) |
| `PATCH`, `DELETE /decisions/{id}/criteria/{criterion_id}` | Changes or deletes a Criterion |
| `PUT /decisions/{id}/scores/{option_id}/{criterion_id}` | Body: `score` 1 to 5, or `null` to empty the cell |
| `POST /decisions/{id}/criteria/suggestions` | AI. 200 and `{"suggestions": [{"name", "reason"}]}`, 1 to 5 of them. Saves none of them |
| `POST /decisions/{id}/analysis` | AI. 200 and the Decision, with the analysis and the proposed scores saved |
| `PATCH`, `DELETE /decisions/{id}/analysis/{item_id}` | Changes (`text`, `likelihood`, `impact`) or deletes one item |

A Decision:

| Field | Value |
|---|---|
| `id`, `title`, `objective` | text, `title` and `objective` not empty |
| `deadline` | `"2026-12-30"`, or null |
| `category` | `work`, `money`, `personal`, `people`, `other`, or null |
| `importance` | `low`, `medium`, `high`, or null |
| `reversibility` | `easy`, `hard`, `one-way`, or null |
| `status`, `created_at` | `open` for a new one |
| `wait_option` | true while "do nothing / wait" is on. True for a new Decision |
| `options` | list of `{id, name, description, rough_cost, rough_time, is_wait, option_score, analysis}`, oldest first, "do nothing / wait" last and only while it is on. Switching it off keeps its scores and analysis for later |
| `options[].option_score` | a number, or null while any of its cells is empty or there are no Criteria |
| `options[].analysis` | list of `{id, section, text, likelihood, impact, edited}`. `section`: `pro`, `con`, `risk`, `short_term`, `long_term`, `cost_benefit`, `question`. `likelihood` and `impact` are `low`, `medium` or `high` for a risk and null otherwise |
| `criteria` | list of `{id, name, weight}`, oldest first |
| `scores` | list of `{option_id, criterion_id, score, reason, by}`, filled cells only. `by`: `user` or `ai`. `reason` is null for `user` |
| `result` | `{"best": [option ids], "changes": [{criterion_id, weight, best}]}` |

- `result.best`: the ids with the highest Option Score, several when they tie, none when fewer than two Options have one. Options without an Option Score are left out.
- `result.changes`: each Criterion whose weight, moved by 1 within 1 to 5, makes one Option win alone that doesn't win alone now. `weight` is the new weight, `best` that Option's id. In the order of the Criteria, lower weight first.
- 422 with `detail` as a readable sentence: no title or objective, a value outside its list, a seventh Option (also by switching "do nothing / wait" on), analysis with fewer than 2 Options, a weight or score outside 1 to 5. Nothing is saved.
- 404 for an id that doesn't exist, belongs to someone else, or belongs to another Decision.
- Length limits, because this text goes to the AI: `title` and names 200 characters, `rough_cost` and `rough_time` 200, `description` 2,000, `objective` 4,000, an analysis item 1,000. 20 Criteria at most.

## AI calls

| Answer | When |
|---|---|
| 429, with `Retry-After` in seconds | 30 calls today or $3 this month are used up. `detail` says when AI is available again, in the user's time zone. The day and the month are the user's own. When only calls that are still running are in the way, `detail` says so instead, and `Retry-After` is 120 at most |
| 502 | The answer was invalid twice. Nothing is saved |
| 503 | The AI service can't be reached, is too slow, refuses, or isn't set up |

- Every request to the AI service counts as a call, so a retry counts too and is not made once the limit is reached. Only an invalid answer is retried, once.
- A second analysis replaces the items and scores that came from AI. Items the user edited and cells the user filled stay.
- No database transaction stays open while waiting for the AI.
- `ai_calls` holds one row per call: `user_id`, `created_at`, `feature` (`criteria-suggestion`, `decision-analysis`), `model`, `input_tokens`, `output_tokens`, `cost_usd`, `duration_ms`. The row is written before the call with the highest cost it could have, and corrected after it, so calls made at the same moment can't pass the limit together. Texts are never logged.

### The AI service

- `POST {NEON_AI_GATEWAY_BASE_URL}/gemini/v1beta/models/{model}:generateContent` with `Authorization: Bearer {NEON_AI_GATEWAY_TOKEN}`. Neon sets both variables on a deployed function. Without them, AI is unavailable and the rest works.
- Models: `gemini-3-5-flash-lite` for `criteria-suggestion`, `gemini-4-neon` for `decision-analysis`. `AI_SMALL_MODEL` and `AI_DECISION_MODEL` choose another one whose price the adapter knows. Prices per million tokens, input and output: $0.30 and $2.50, $3 and $15. Thinking tokens count as output.
- `systemInstruction` is the prompt file and nothing else. `contents` is one user turn with one text part: a JSON object with the data. User text is only ever in there. Nothing else about the user is sent.
- `generationConfig` asks for JSON with a `responseSchema` and caps the output. The answer is validated again in code.
- The answer's text is the `text` of the first candidate's parts, without parts marked `thought`. Usage is in `usageMetadata`: `promptTokenCount`, `candidatesTokenCount`, `thoughtsTokenCount`.

| Feature | Data sent | Answer |
|---|---|---|
| `criteria-suggestion` | `{title, objective, category, criteria: [names already there]}` | `{"criteria": [{"name", "reason"}]}`, 1 to 5, none already there |
| `decision-analysis` | `{title, objective, deadline, category, importance, reversibility, options: [{option, name, description, rough_cost, rough_time}], criteria: [{criterion, name, weight}]}`, where `option` is `option_1`, `option_2` and so on, and `criterion` is `criterion_1` and so on | `{"options": [{"option", "pros": [text], "cons": [text], "risks": [{"text", "likelihood", "impact"}], "short_term": text, "long_term": text, "cost_benefit": text, "questions": [text], "scores": [{"criterion", "score", "reason"}]}]}` |

An analysis is valid when it has every Option exactly once, at least one entry in each section, and exactly one score from 1 to 5 with a reason for each Criterion. An unknown field, Option or Criterion makes it invalid.

## Scoring

`howsure.domain.scoring`, pure code, exact arithmetic:

- `option_score(cells: Iterable[tuple[int, int | None]]) -> Fraction | None`. Each cell is `(weight, score)`. None without cells or with an empty one.
- `evaluate(weights: Mapping[C, int], scores: Mapping[tuple[O, C], int], options: Sequence[O]) -> Evaluation`, with `option_scores: dict[O, Fraction | None]`, `best: list[O]` and `changes: list[WeightChange]` (`criterion`, `weight`, `best`), as described under `result`.
- Ties are judged on the exact value. The API sends `option_score` rounded to one decimal.

## Database

New columns can be empty or have a default, because older inserts name only the first columns. A Decision without a title shows its objective as the title.

- `decisions`: the fields above. `options`: the fields above and `is_wait`. `scores`: `reason`, `by`.
- `analysis_items`, `ai_calls`: new. The rules at the top of `0001_account.sql` apply.

## Web

| Page | Names |
|---|---|
| `/decisions` | Link "New Decision". A list named "Decisions", one link with the title per Decision |
| `/decisions/new` | "Title", "Objective", "Deadline", "Category", "Importance", "Reversibility" (selects, "Not set" first), button "Save". Then `/decisions/<id>` |
| `/decisions/<id>/edit` | The same form, filled in. Then `/decisions/<id>` |
| `/decisions/<id>` | Heading with the title, the values that are set, link "Edit", then the regions below |

Regions of `/decisions/<id>`, each named by its heading:

| Region | Names |
|---|---|
| "Options" | A list named "Options". Each Option: its name and values, buttons "Edit <name>" and "Delete <name>". Fields "Option name", "Description", "Rough cost", "Rough time", button "Add Option". Checkbox "Do nothing / wait" |
| "Criteria" | A list named "Criteria". Each: its name, a select "Weight of <name>", button "Delete <name>". Fields "New Criterion" and "Weight", button "Add Criterion". Button "Suggest Criteria". Suggestions are in a list named "Suggested Criteria", each with buttons "Accept <name>" and "Dismiss <name>" |
| "Scoring Matrix" | A table. A select "<option>, <criterion>" per cell (empty, 1 to 5). A cell filled by AI shows "AI estimate" and its reason, one filled by the user "Yours". An empty cell shows "No score yet". A row "Option Score" with a number, or "Fill in every cell" |
| "Result" | "Highest Option Score: <name>", or "Tied for the highest Option Score: <name> and <name>". A list named "What would change it": "If <criterion> had weight 4 instead of 3, <option> would win." Without any: "No single weight change of 1 changes the result." |
| "Analysis" | Button "Analyse Options". Per Option a part headed by its name, with "Pros", "Cons", "Risks", "Short-term impact", "Long-term impact", "Cost and benefit", "Unanswered questions". Each item has buttons "Edit <text>" and "Delete <text>". While editing: a field "Text" (and "Likelihood", "Impact" for a risk), button "Save" |

- A weight or a cell is saved when it is chosen. The page shows what the API answers.
- AI text is shown as plain text.
- AI problems are shown where the button is. Everything else on the page keeps working.

## Evals

`evals/<feature>/cases.json` holds at least 15 cases per AI use. `python evals/run.py <feature>` runs them against the real AI service with the same prompt, schema and validation as the API, and fails when a case fails. It is started by hand, needs `NEON_AI_GATEWAY_BASE_URL` and `NEON_AI_GATEWAY_TOKEN`, and is never part of the tests.
