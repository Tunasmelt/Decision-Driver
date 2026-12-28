"use client";

import { useCallback } from "react";
import { Loading } from "@/components/shell/loading";
import { useAnswer } from "@/components/shell/use-answer";
import { TaskForm } from "../../task-form";
import { getTask } from "../../tasks";

export function EditTask({ id }: { id: string }) {
  const { answer, retry } = useAnswer(useCallback(() => getTask(id), [id]));
  return answer?.data ? <TaskForm task={answer.data} /> : <Loading problem={answer?.problem} retry={retry} />;
}
