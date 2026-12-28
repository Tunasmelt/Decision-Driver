"use client";

import Link from "next/link";
import { useCallback, useRef, useState, type ReactNode } from "react";
import type { Answer } from "@/components/shell/api";
import { AppShell } from "@/components/shell/app-shell";
import { Button, Problem } from "@/components/shell/form";
import { Loading } from "@/components/shell/loading";
import { useProfile } from "@/components/shell/profile";
import { useAnswer } from "@/components/shell/use-answer";
import { quietLink } from "../look";
import {
  changeTask,
  due,
  getTask,
  progress,
  showEstimate,
  statuses,
  withTime,
  type Task,
  type TaskInShort,
} from "../tasks";
import { DeleteTask } from "./delete-task";
import { Notes } from "./notes";
import { Subtasks } from "./subtasks";

type Opened = { task: Task; parent?: Task };

/** The Task and, for a Subtask, the Task it belongs to. */
async function openTask(id: string): Promise<Answer<Opened>> {
  const { data: task, problem } = await getTask(id);
  if (!task) return { problem };
  if (!task.parent_id) return { data: { task } };
  const parent = await getTask(task.parent_id);
  return parent.data ? { data: { task, parent: parent.data } } : { problem: parent.problem };
}

export function TaskPage({ id }: { id: string }) {
  const { answer, setAnswer, retry } = useAnswer(useCallback(() => withTime(openTask(id)), [id]));

  const update = (change: (task: Task) => Task) =>
    setAnswer((last) =>
      last?.data
        ? { data: { data: { ...last.data.data, task: change(last.data.data.task) }, now: new Date() } }
        : last,
    );

  return (
    // Breaks a long word in the title, which would otherwise widen the page.
    <div className="wrap-break-word">
      <AppShell title={answer?.data?.data.task.title ?? "Task"}>
        {answer?.data ? (
          <OpenedTask {...answer.data.data} now={answer.data.now} update={update} />
        ) : (
          <Loading problem={answer?.problem} retry={retry} />
        )}
      </AppShell>
    </div>
  );
}

const Section = ({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) => (
  <section className="flex flex-col gap-3 pt-2">
    <div className="flex items-baseline justify-between gap-4">
      <h2 className="text-lg font-semibold">{title}</h2>
      {aside && <p className="text-muted tabular-nums">{aside}</p>}
    </div>
    {children}
  </section>
);

const Fact = ({ name, children }: { name: string; children: ReactNode }) => (
  <div className="grid grid-cols-[6.5rem_1fr] gap-x-4">
    <dt className="text-muted">{name}</dt>
    <dd className="min-w-0 wrap-anywhere">{children}</dd>
  </div>
);

function OpenedTask({
  task,
  parent,
  now,
  update,
}: Opened & { now: Date; update: (change: (task: Task) => Task) => void }) {
  const { answer: profile, timeZone } = useProfile();
  const dueAt = due(task, now, timeZone);

  const saveSubtask = ({ id, title, status }: TaskInShort) =>
    update((last) => {
      const known = last.subtasks.some((subtask) => subtask.id === id);
      const saved = { id, title, status };
      return {
        ...last,
        subtasks: known
          ? last.subtasks.map((subtask) => (subtask.id === id ? saved : subtask))
          : [...last.subtasks, saved],
      };
    });

  return (
    <div className="flex flex-col gap-8">
      <dl className="flex flex-col gap-2">
        {parent && (
          <Fact name="Subtask of">
            <Link href={`/tasks/${parent.id}`} className="text-accent underline underline-offset-2">
              {parent.title}
            </Link>
          </Fact>
        )}
        <Fact name="Status">
          {statuses[task.status]}
          {task.blocked && <span className="font-medium"> · Blocked</span>}
        </Fact>
        {/* Waits for the profile, so that the date is never judged in another time zone first. */}
        {dueAt && profile && (
          <Fact name="Due">
            <span className="inline-block first-letter:uppercase">{dueAt.when}</span>
            {dueAt.overdue && <span className="font-medium text-danger"> · Overdue</span>}
          </Fact>
        )}
        {task.priority && <Fact name="Priority">{task.priority}</Fact>}
        {task.estimate_minutes && <Fact name="Estimate">{showEstimate(task.estimate_minutes)}</Fact>}
        {task.category && <Fact name="Category">{task.category}</Fact>}
        {task.pinned && <Fact name="Pinned">Yes</Fact>}
      </dl>
      <Actions task={task} onSaved={(saved) => update(() => saved)} />
      {task.notes && (
        <Section title="Notes">
          <Notes>{task.notes}</Notes>
        </Section>
      )}
      {task.blocked_by.length > 0 && (
        <Section title="Blocked by">
          <ul role="list" aria-label="Blocked by" className="divide-y divide-line border-y border-line">
            {task.blocked_by.map(({ id, title, status }) => (
              <li key={id} className="flex items-start justify-between gap-4">
                <Link href={`/tasks/${id}`} className="min-w-0 flex-1 py-2.5 wrap-anywhere hover:underline">
                  {title}
                </Link>
                <span className="shrink-0 py-3 text-sm text-muted">{statuses[status]}</span>
              </li>
            ))}
          </ul>
        </Section>
      )}
      {!task.parent_id && (
        <Section title="Subtasks" aside={progress(task)}>
          <Subtasks task={task} onSaved={saveSubtask} />
        </Section>
      )}
    </div>
  );
}

function Actions({ task, onSaved }: { task: Task; onSaved: (task: Task) => void }) {
  const edit = useRef<HTMLAnchorElement>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();

  async function drop() {
    if (busy) return;
    setBusy(true);
    setProblem(undefined);
    const dropped = await changeTask(task.id, { status: "dropped" });
    setBusy(false);
    if (!dropped.data) {
      setProblem(dropped.problem);
      return;
    }
    // "Drop" goes away, and Edit is where the status can be changed back.
    edit.current?.focus();
    onSaved(dropped.data);
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-3">
        <Link ref={edit} href={`/tasks/${task.id}/edit`} className={quietLink}>
          Edit
        </Link>
        {task.status !== "dropped" && (
          <Button busy={busy} onClick={drop}>
            Drop
          </Button>
        )}
        <DeleteTask task={task} />
      </div>
      {problem && <Problem>{problem}</Problem>}
    </div>
  );
}
