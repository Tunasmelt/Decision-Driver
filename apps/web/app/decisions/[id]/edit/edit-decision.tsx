"use client";

import { useCallback } from "react";
import { Loading } from "@/components/shell/loading";
import { useAnswer } from "@/components/shell/use-answer";
import { DecisionForm } from "../../decision-form";
import { getDecision } from "../../decisions";

export function EditDecision({ id }: { id: string }) {
  const { answer, retry } = useAnswer(useCallback(() => getDecision(id), [id]));
  return answer?.data ? (
    <DecisionForm decision={answer.data} />
  ) : (
    <Loading problem={answer?.problem} retry={retry} />
  );
}
