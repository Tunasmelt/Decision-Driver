"use client";

import Link from "next/link";
import { Loading } from "@/components/shell/loading";
import { useAnswer } from "@/components/shell/use-answer";
import { capitalised, listDecisions, showDate } from "./decisions";

export function DecisionList() {
  const { answer, retry } = useAnswer(listDecisions);
  if (!answer?.data) return <Loading problem={answer?.problem} retry={retry} />;
  if (answer.data.length === 0) return <p className="text-muted">No Decisions yet.</p>;
  return (
    <ul role="list" aria-label="Decisions" className="divide-y divide-line border-y border-line">
      {answer.data.map(({ id, title, deadline, category, importance }) => {
        const facts = [
          deadline && `Deadline ${showDate(deadline)}`,
          category && capitalised(category),
          importance && `${capitalised(importance)} importance`,
        ].filter(Boolean);
        return (
          <li key={id} className="py-1.5">
            <Link href={`/decisions/${id}`} className="block py-2.5 font-medium wrap-anywhere hover:underline">
              {title}
            </Link>
            {facts.length > 0 && (
              <p className="-mt-1.5 flex flex-wrap gap-x-4 gap-y-0.5 pb-1.5 text-sm text-muted">
                {facts.map((fact) => (
                  <span key={fact}>{fact}</span>
                ))}
              </p>
            )}
          </li>
        );
      })}
    </ul>
  );
}
