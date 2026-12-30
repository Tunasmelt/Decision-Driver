import { useId } from "react";
import type { Decision } from "../decisions";
import { Region } from "./parts";

const inWords = new Intl.ListFormat("en-GB");

export function Result({ decision: { options, criteria, result } }: { decision: Decision }) {
  const headingId = useId();
  const optionName = (id: string) => options.find((option) => option.id === id)?.name ?? "";
  const best = result.best.map(optionName);
  if (best.length === 0)
    return (
      <Region title="Result">
        <p className="text-muted">Shown once at least two Options have an Option Score.</p>
      </Region>
    );
  return (
    <Region title="Result">
      <p className="text-lg font-medium wrap-anywhere">
        {best.length === 1
          ? `Highest Option Score: ${best[0]}`
          : `Tied for the highest Option Score: ${inWords.format(best)}`}
      </p>
      {result.changes.length === 0 ? (
        <p>No single weight change of 1 changes the result.</p>
      ) : (
        <div className="flex flex-col gap-2">
          <h3 id={headingId} className="font-semibold">
            What would change it
          </h3>
          <ul role="list" aria-labelledby={headingId} className="flex flex-col gap-2 wrap-anywhere">
            {result.changes.map(({ criterion_id, weight, best: winner }) => {
              const criterion = criteria.find(({ id }) => id === criterion_id);
              return (
                <li key={`${criterion_id} ${weight}`}>
                  {`If ${criterion?.name} had weight ${weight} instead of ${criterion?.weight}, ${optionName(winner)} would win.`}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </Region>
  );
}
