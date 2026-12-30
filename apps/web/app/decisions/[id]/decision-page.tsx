"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { AppShell } from "@/components/shell/app-shell";
import { Loading } from "@/components/shell/loading";
import { quietLink } from "../../tasks/look";
import { capitalised, showDate, type Decision } from "../decisions";
import { Analysis } from "./analysis";
import { Criteria } from "./criteria";
import { Options } from "./options";
import { Result } from "./result";
import { ScoringMatrix } from "./scoring-matrix";
import { useDecision } from "./use-decision";

export function DecisionPage({ id }: { id: string }) {
  const { answer, retry, save, analyse } = useDecision(id);
  const decision = answer?.data;
  return (
    // Breaks a long word in the title, which would otherwise widen the page.
    <div className="wrap-break-word">
      <AppShell title={decision?.title ?? "Decision"}>
        {decision ? (
          <div className="flex flex-col gap-12">
            <About decision={decision} />
            <Options decision={decision} save={save} />
            <Criteria decision={decision} save={save} />
            <ScoringMatrix decision={decision} save={save} />
            <Result decision={decision} />
            <Analysis decision={decision} save={save} analyse={analyse} />
          </div>
        ) : (
          <Loading problem={answer?.problem} retry={retry} />
        )}
      </AppShell>
    </div>
  );
}

const Fact = ({ name, children }: { name: string; children: ReactNode }) => (
  <div className="grid grid-cols-[6.5rem_1fr] gap-x-4">
    <dt className="text-muted">{name}</dt>
    <dd className="min-w-0 whitespace-pre-line wrap-anywhere">{children}</dd>
  </div>
);

function About({ decision }: { decision: Decision }) {
  const { id, objective, status, deadline, category, importance, reversibility } = decision;
  return (
    <div className="flex flex-col gap-6">
      <dl className="flex flex-col gap-2">
        <Fact name="Objective">{objective}</Fact>
        <Fact name="Status">{capitalised(status)}</Fact>
        {deadline && <Fact name="Deadline">{showDate(deadline)}</Fact>}
        {category && <Fact name="Category">{capitalised(category)}</Fact>}
        {importance && <Fact name="Importance">{capitalised(importance)}</Fact>}
        {reversibility && <Fact name="Reversibility">{capitalised(reversibility)}</Fact>}
      </dl>
      <div className="flex">
        <Link href={`/decisions/${id}/edit`} className={quietLink}>
          Edit
        </Link>
      </div>
    </div>
  );
}
