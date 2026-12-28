"use client";

import { useRouter } from "next/navigation";
import { useId, useRef, useState } from "react";
import { answerOf, api } from "@/components/shell/api";
import { Button, Problem } from "@/components/shell/form";
import type { Task } from "../tasks";

export function DeleteTask({ task }: { task: Task }) {
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  const count = task.subtasks.length;

  async function onDelete() {
    if (busy) return;
    setBusy(true);
    setProblem(undefined);
    const deleted = await answerOf(
      api.DELETE("/v1/tasks/{task_id}", { params: { path: { task_id: task.id } } }),
    );
    // Stays busy after deleting, because this page is about something that is gone.
    if (!deleted.problem) return router.replace("/tasks");
    setProblem(deleted.problem);
    setBusy(false);
  }

  return (
    <>
      <Button className="text-danger" onClick={() => dialog.current?.showModal()}>
        Delete
      </Button>
      <dialog
        ref={dialog}
        aria-labelledby={`${id}-heading`}
        aria-describedby={`${id}-about`}
        // Once deletion is sent it can't be cancelled. Settings' delete-account.tsx says why it takes both.
        closedby={busy ? "none" : undefined}
        onCancel={(event) => busy && event.preventDefault()}
        onClose={() => setProblem(undefined)}
        className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl border border-line bg-surface p-6 text-ink backdrop:bg-ink/40 dark:backdrop:bg-page/80"
      >
        <div className="flex flex-col gap-4">
          <h2 id={`${id}-heading`} className="text-xl font-semibold tracking-tight">
            Delete this {task.parent_id ? "Subtask" : "Task"}?
          </h2>
          <p id={`${id}-about`}>
            {count > 0 && `This also deletes ${count} ${count === 1 ? "Subtask" : "Subtasks"}. `}
            This can’t be undone.
          </p>
          {problem && <Problem>{problem}</Problem>}
          <div className="flex flex-wrap justify-end gap-3">
            <Button busy={busy} onClick={() => !busy && dialog.current?.close()}>
              Cancel
            </Button>
            <Button look="danger" busy={busy} onClick={onDelete}>
              Delete Task
            </Button>
          </div>
        </div>
      </dialog>
    </>
  );
}
