"use client";

import { useId } from "react";
import { Problem } from "@/components/shell/form";
import { cn } from "@/lib/utils";
import { oneToFive, setScore, type Criterion, type Decision, type Option } from "../decisions";
import { Region } from "./parts";
import { useChoice, type Save } from "./use-decision";

const cell = "border-b border-line px-3 py-3 text-left align-top font-normal";
const firstColumn = "sticky left-0 z-1 border-r bg-page pl-0";
// A name can have 200 characters. The Options and Criteria above show it in full.
const name = "line-clamp-4 font-medium wrap-anywhere";

export function ScoringMatrix({ decision, save }: { decision: Decision; save: Save }) {
  const { options, criteria, scores } = decision;
  if (options.length === 0 || criteria.length === 0)
    return (
      <Region title="Scoring Matrix">
        <p className="text-muted">
          Add {options.length === 0 ? "an Option" : "a Criterion"} to start scoring.
        </p>
      </Region>
    );
  return (
    <Region title="Scoring Matrix">
      <p className="text-muted">
        How good each Option is on each Criterion, from 1 (worst) to 5 (best). A low cost gets a high score.
      </p>
      <div
        role="group"
        aria-label="Scores of all Options"
        // Lets the arrow keys scroll it.
        tabIndex={0}
        className="relative scroll-pl-32 overflow-x-auto sm:scroll-pl-44"
      >
        {/* Borders that are not collapsed stay with the first column when it sticks. */}
        <table aria-label="Scoring Matrix" className="w-full table-fixed border-separate border-spacing-0">
          <colgroup>
            <col className="w-28 sm:w-40" />
            {options.map(({ id }) => (
              <col key={id} className="w-40" />
            ))}
          </colgroup>
          <thead>
            <tr>
              <th scope="col" className={cn(cell, firstColumn, "text-sm text-muted")}>
                Criterion
              </th>
              {options.map((option) => (
                <th key={option.id} scope="col" className={cell}>
                  <span className={name}>{option.name}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {criteria.map((criterion) => (
              <tr key={criterion.id}>
                <th scope="row" className={cn(cell, firstColumn, "pr-2")}>
                  <span className={name}>{criterion.name}</span>
                  <span className="text-sm text-muted">Weight {criterion.weight}</span>
                </th>
                {options.map((option) => (
                  <ScoreCell
                    key={option.id}
                    decisionId={decision.id}
                    option={option}
                    criterion={criterion}
                    filled={scores.find(
                      (score) => score.option_id === option.id && score.criterion_id === criterion.id,
                    )}
                    save={save}
                  />
                ))}
              </tr>
            ))}
            <tr>
              <th scope="row" className={cn(cell, firstColumn, "pr-2 font-medium")}>
                Option Score
              </th>
              {options.map(({ id, option_score }) => (
                <td key={id} className={cell}>
                  {option_score === null ? (
                    <span className="text-sm text-muted">Fill in every cell</span>
                  ) : (
                    <span className="text-lg font-semibold tabular-nums">{option_score}</span>
                  )}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </Region>
  );
}

function ScoreCell({
  decisionId,
  option,
  criterion,
  filled,
  save,
}: {
  decisionId: string;
  option: Option;
  criterion: Criterion;
  filled?: Decision["scores"][number];
  save: Save;
}) {
  const noteId = useId();
  const { value, busy, problem, choose } = useChoice(`${filled?.score ?? ""}`, save, (chosen) =>
    setScore(decisionId, option.id, criterion.id, chosen ? Number(chosen) : null),
  );
  return (
    <td aria-busy={busy} className={cell}>
      <select
        aria-label={`${option.name}, ${criterion.name}`}
        aria-describedby={noteId}
        value={value}
        onChange={({ target }) => choose(target.value)}
        className="h-11 w-full rounded-lg border border-field-line bg-surface px-3 text-base text-ink"
      >
        <option value="">–</option>
        {oneToFive.map((score) => (
          <option key={score}>{score}</option>
        ))}
      </select>
      <div id={noteId} className={cn("mt-1.5 text-sm transition-opacity wrap-anywhere", busy && "opacity-60")}>
        {!filled ? (
          <p>No score yet</p>
        ) : filled.by === "user" ? (
          <p className="text-muted">Yours</p>
        ) : (
          <>
            <p className="text-muted">AI estimate</p>
            <p>{filled.reason}</p>
          </>
        )}
      </div>
      {problem && <Problem>{problem}</Problem>}
    </td>
  );
}
