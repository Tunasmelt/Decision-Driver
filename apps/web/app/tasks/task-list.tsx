"use client";

import { Pin } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { Problem } from "@/components/shell/form";
import { Loading } from "@/components/shell/loading";
import { useProfile } from "@/components/shell/profile";
import { useAnswer } from "@/components/shell/use-answer";
import { cn } from "@/lib/utils";
import { checkbox } from "./look";
import {
  changeTask,
  due,
  isOpen,
  listTasks,
  progress,
  showEstimate,
  withTime,
  type Show,
  type Task,
} from "./tasks";

const none: Record<Show, string> = {
  open: "No open Tasks.",
  done: "No done Tasks.",
  dropped: "No dropped Tasks.",
};

export function TaskList({ show }: { show: Show }) {
  const { answer: profile, timeZone } = useProfile();
  const load = useCallback(() => withTime(listTasks(show)), [show]);
  const { answer, setAnswer, retry } = useAnswer(load);
  const list = useRef<HTMLDivElement>(null);
  const pressed = useRef<string>(undefined);
  const newest = useRef(0);

  /** Any change can move or unblock other Tasks, so the whole list is asked for again. */
  async function reload(pressedId: string) {
    const mine = ++newest.current;
    const given = await load();
    if (mine !== newest.current) return;
    pressed.current = pressedId;
    setAnswer(given);
  }

  // A control that moved or left with its Task loses the focus. This gives it back, or to the list.
  useEffect(() => {
    if (!pressed.current) return;
    if (document.activeElement === document.body)
      (document.getElementById(pressed.current) ?? list.current)?.focus({ preventScroll: true });
    pressed.current = undefined;
  }, [answer]);

  // Waits for the profile too, so that due dates are never judged in another time zone first.
  if (!answer?.data || !profile) return <Loading problem={answer?.problem} retry={retry} />;
  const { data: tasks, now } = answer.data;
  return (
    <div ref={list} tabIndex={-1} className="outline-none">
      {tasks.length === 0 ? (
        <p className="text-muted">{none[show]}</p>
      ) : (
        <ol role="list" aria-label="Tasks" className="divide-y divide-line border-y border-line">
          {tasks.map((task) => (
            <TaskItem key={task.id} task={task} now={now} timeZone={timeZone} onChanged={reload} />
          ))}
        </ol>
      )}
    </div>
  );
}

function TaskItem({
  task,
  now,
  timeZone,
  onChanged,
}: {
  task: Task;
  now: Date;
  timeZone: string;
  onChanged: (pressedId: string) => Promise<void>;
}) {
  const id = useId();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  const { title, status, pinned, priority, estimate_minutes, category } = task;
  const done = status === "done";
  const dueAt = due(task, now, timeZone);

  async function change(changes: Parameters<typeof changeTask>[1], pressedId: string) {
    if (busy) return;
    setBusy(true);
    setProblem(undefined);
    const changed = await changeTask(task.id, changes);
    if (changed.problem) setProblem(changed.problem);
    else await onChanged(pressedId);
    setBusy(false);
  }

  const facts = [
    task.blocked && { text: "Blocked", className: "font-medium text-ink" },
    dueAt?.overdue && { text: `Overdue · ${dueAt.when}`, className: "font-medium text-danger" },
    dueAt && !dueAt.overdue && isOpen(task) && { text: `Due ${dueAt.when}` },
    status === "doing" && { text: "Doing" },
    priority && { text: `Priority ${priority}` },
    estimate_minutes && { text: showEstimate(estimate_minutes) },
    progress(task) && { text: progress(task) },
    category && { text: category },
  ].filter((fact) => !!fact);

  return (
    <li aria-busy={busy} className="py-1.5">
      <div className={cn("flex items-start gap-1 transition-opacity", busy && "opacity-60")}>
        <label className="-ml-3 flex size-11 shrink-0 cursor-pointer items-center justify-center">
          {/* Shows what is saved, so it only changes once the API has answered. */}
          <input
            id={`${id}-done`}
            type="checkbox"
            aria-label={`Complete ${title}`}
            aria-disabled={busy}
            checked={done}
            onChange={() => change({ status: done ? "todo" : "done" }, `${id}-done`)}
            className={checkbox}
          />
        </label>
        <div className="min-w-0 flex-1 pb-1.5">
          <Link
            href={`/tasks/${task.id}`}
            className="block py-2.5 font-medium wrap-anywhere hover:underline"
          >
            {title}
          </Link>
          {facts.length > 0 && (
            <p className="-mt-1.5 flex flex-wrap gap-x-4 gap-y-0.5 text-sm text-muted tabular-nums">
              {facts.map(({ text, className }, place) => (
                <span key={place} className={cn("min-w-0 wrap-anywhere", className)}>
                  {text}
                </span>
              ))}
            </p>
          )}
        </div>
        <button
          id={`${id}-pin`}
          type="button"
          aria-label={`${pinned ? "Unpin" : "Pin"} ${title}`}
          aria-disabled={busy}
          onClick={() => change({ pinned: !pinned }, `${id}-pin`)}
          className={cn(
            "-mr-3 flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-lg aria-disabled:cursor-default",
            pinned ? "text-accent" : "text-muted hover:text-ink",
          )}
        >
          <Pin aria-hidden className={cn("size-5", pinned && "fill-current")} />
        </button>
      </div>
      {problem && (
        <div className="pb-2 pl-9">
          <Problem>{problem}</Problem>
        </div>
      )}
    </li>
  );
}
