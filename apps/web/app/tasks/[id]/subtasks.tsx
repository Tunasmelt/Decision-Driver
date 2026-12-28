"use client";

import Link from "next/link";
import { useState, type SubmitEvent } from "react";
import { answerOf, api } from "@/components/shell/api";
import { Button, Field, Problem } from "@/components/shell/form";
import { cn } from "@/lib/utils";
import { checkbox } from "../look";
import { changeTask, statuses, type Task, type TaskInShort } from "../tasks";

export function Subtasks({ task, onSaved }: { task: Task; onSaved: (subtask: TaskInShort) => void }) {
  return (
    <div className="flex flex-col gap-4">
      {task.subtasks.length > 0 && (
        <ul role="list" aria-label="Subtasks" className="divide-y divide-line border-y border-line">
          {task.subtasks.map((subtask) => (
            <SubtaskItem key={subtask.id} subtask={subtask} onSaved={onSaved} />
          ))}
        </ul>
      )}
      <NewSubtask parentId={task.id} onSaved={onSaved} />
    </div>
  );
}

function SubtaskItem({ subtask, onSaved }: { subtask: TaskInShort; onSaved: (subtask: TaskInShort) => void }) {
  const { id, title, status } = subtask;
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();

  async function onChange() {
    if (busy) return;
    setBusy(true);
    setProblem(undefined);
    const changed = await changeTask(id, { status: status === "done" ? "todo" : "done" });
    setBusy(false);
    if (changed.data) onSaved(changed.data);
    else setProblem(changed.problem);
  }

  return (
    <li aria-busy={busy} className="py-1">
      <div className={cn("flex items-start gap-1 transition-opacity", busy && "opacity-60")}>
        <label className="-ml-3 flex size-11 shrink-0 cursor-pointer items-center justify-center">
          {/* Shows what is saved, so it only changes once the API has answered. */}
          <input
            type="checkbox"
            aria-label={`Complete ${title}`}
            aria-disabled={busy}
            checked={status === "done"}
            onChange={onChange}
            className={checkbox}
          />
        </label>
        <Link href={`/tasks/${id}`} className="min-w-0 flex-1 py-2.5 wrap-anywhere hover:underline">
          {title}
        </Link>
        {(status === "doing" || status === "dropped") && (
          <span className="py-3 text-sm text-muted">{statuses[status]}</span>
        )}
      </div>
      {problem && (
        <div className="pb-2 pl-9">
          <Problem>{problem}</Problem>
        </div>
      )}
    </li>
  );
}

function NewSubtask({ parentId, onSaved }: { parentId: string; onSaved: (subtask: TaskInShort) => void }) {
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();

  async function onSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const title = typed.trim();
    if (!title) {
      setProblem("Enter a title for the Subtask.");
      return;
    }
    setBusy(true);
    setProblem(undefined);
    const added = await answerOf(api.POST("/v1/tasks", { body: { title, parent_id: parentId } }));
    setBusy(false);
    if (!added.data) {
      setProblem(added.problem);
      return;
    }
    onSaved(added.data);
    // Keeps what was typed while the Subtask was being saved.
    setTyped((now) => (now === typed ? "" : now));
  }

  return (
    <form method="post" noValidate onSubmit={onSubmit} className="flex flex-col gap-3 sm:flex-row sm:items-start">
      <div className="min-w-0 flex-1">
        <Field label="New Subtask" problem={problem}>
          {(control) => (
            <input
              {...control}
              autoComplete="off"
              value={typed}
              onChange={(event) => {
                setTyped(event.target.value);
                setProblem(undefined);
              }}
            />
          )}
        </Field>
      </div>
      {/* The margin is the height of the label, so the button lines up with the field. */}
      <Button type="submit" busy={busy} className="self-start sm:mt-6.5">
        Add Subtask
      </Button>
    </form>
  );
}
