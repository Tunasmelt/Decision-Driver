"use client";

import { X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type SubmitEvent } from "react";
import { answerOf, api } from "@/components/shell/api";
import { Button, Field, Problem } from "@/components/shell/form";
import { useAnswer } from "@/components/shell/use-answer";
import { cn } from "@/lib/utils";
import { quietLink } from "./look";
import { changeTask, listTasks, statuses, type Status, type Task, type TaskInShort } from "./tasks";

type Values = Pick<
  Task,
  "title" | "notes" | "due_date" | "due_time" | "estimate_minutes" | "priority" | "category" | "status"
> & { blocked_by: string[] };
type Problems = Partial<Record<"title" | "due_date" | "due_time" | "estimate_minutes" | "form", string>>;

const MOST_MINUTES = 2 ** 31 - 1;
const loadOpenTasks = () => listTasks("open");
const control = (form: HTMLFormElement, name: string) => form.elements.namedItem(name) as HTMLInputElement;

/** What was typed, or what is wrong with it. */
function read(form: HTMLFormElement, blockers: TaskInShort[]): { values: Values; problems: Problems } {
  const text = (name: string) => control(form, name).value.trim();
  const estimate = text("estimate_minutes");
  const notAddedYet = text("blocker");
  const values: Values = {
    title: text("title"),
    notes: text("notes") ? control(form, "notes").value : null,
    due_date: text("due_date") || null,
    due_time: text("due_time") || null,
    estimate_minutes: estimate ? Number(estimate) : null,
    priority: Number(text("priority")) || null,
    category: text("category") || null,
    status: text("status") as Status,
    blocked_by: [...blockers.map(({ id }) => id), ...(notAddedYet ? [notAddedYet] : [])],
  };
  const problems: Problems = {};
  if (!values.title) problems.title = "Enter a title for the Task.";
  // A date or time that is only half filled in reads as empty, so it would be dropped without a word.
  if (control(form, "due_date").validity.badInput) problems.due_date = "Finish the due date, or clear it.";
  else if (values.due_time && !values.due_date) problems.due_date = "A due time needs a due date.";
  if (control(form, "due_time").validity.badInput) problems.due_time = "Finish the due time, or clear it.";
  if (estimate && !(/^\d+$/.test(estimate) && Number(estimate) > 0 && Number(estimate) <= MOST_MINUTES))
    problems.estimate_minutes = "Enter a whole number of minutes above 0.";
  return { values, problems };
}

/** Only what differs from the saved Task, so that saving never undoes a change made somewhere else. */
function changesTo(task: Task, values: Values): Partial<Values> {
  const saved = { ...task, blocked_by: task.blocked_by.map(({ id }) => id) };
  return Object.fromEntries(
    Object.entries(values).filter(
      ([field, value]) => JSON.stringify(value) !== JSON.stringify(saved[field as keyof Values]),
    ),
  );
}

/** Creates a Task, or edits the given one. */
export function TaskForm({ task }: { task?: Task }) {
  const router = useRouter();
  const [blockers, setBlockers] = useState<TaskInShort[]>(task?.blocked_by ?? []);
  const [problems, setProblems] = useState<Problems>({});
  const [busy, setBusy] = useState(false);
  const back = task ? `/tasks/${task.id}` : "/tasks";

  async function onSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const { values, problems: found } = read(form, blockers);
    setProblems(found);
    const [first] = Object.keys(found);
    if (first) return control(form, first).focus();
    setBusy(true);
    const { problem } = task
      ? await changeTask(task.id, changesTo(task, values))
      : await answerOf(api.POST("/v1/tasks", { body: values }));
    // Stays busy after saving: the next page is on its way, and a second press would save a second Task.
    if (!problem) return router.replace(back);
    setBusy(false);
    setProblems({ form: problem });
  }

  return (
    <form method="post" noValidate onSubmit={onSubmit} onChange={() => setProblems({})} className="flex flex-col gap-5">
      <Field label="Title" problem={problems.title}>
        {(props) => <input {...props} name="title" autoComplete="off" defaultValue={task?.title} />}
      </Field>
      <Field label="Notes" hint="Markdown works here.">
        {(props) => (
          <textarea
            {...props}
            name="notes"
            rows={6}
            defaultValue={task?.notes ?? ""}
            className={cn(props.className, "h-auto py-2.5")}
          />
        )}
      </Field>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Due date" problem={problems.due_date}>
          {(props) => <input {...props} name="due_date" type="date" defaultValue={task?.due_date ?? ""} />}
        </Field>
        <Field label="Due time" problem={problems.due_time}>
          {(props) => <input {...props} name="due_time" type="time" defaultValue={task?.due_time ?? ""} />}
        </Field>
        <Field label="Estimate (minutes)" problem={problems.estimate_minutes}>
          {(props) => (
            <input
              {...props}
              name="estimate_minutes"
              inputMode="numeric"
              autoComplete="off"
              defaultValue={task?.estimate_minutes ?? ""}
            />
          )}
        </Field>
        <Field label="Priority">
          {(props) => (
            <select {...props} name="priority" defaultValue={task?.priority ?? ""}>
              <option value="">None</option>
              {[1, 2, 3, 4].map((priority) => (
                <option key={priority}>{priority}</option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Category">
          {(props) => <input {...props} name="category" autoComplete="off" defaultValue={task?.category ?? ""} />}
        </Field>
        <Field label="Status">
          {(props) => (
            <select {...props} name="status" defaultValue={task?.status ?? "todo"}>
              {Object.entries(statuses).map(([status, label]) => (
                <option key={status} value={status}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
      </div>
      <BlockedBy taskId={task?.id} blockers={blockers} setBlockers={setBlockers} />
      {problems.form && <Problem>{problems.form}</Problem>}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" look="primary" busy={busy}>
          Save
        </Button>
        <Link href={back} className={quietLink}>
          Cancel
        </Link>
      </div>
    </form>
  );
}

function BlockedBy({
  taskId,
  blockers,
  setBlockers,
}: {
  taskId?: string;
  blockers: TaskInShort[];
  setBlockers: (blockers: TaskInShort[]) => void;
}) {
  const { answer, retry } = useAnswer(loadOpenTasks);
  const select = useRef<HTMLSelectElement>(null);
  const [said, setSaid] = useState("");
  const choices = (answer?.data ?? []).filter(
    ({ id }) => id !== taskId && !blockers.some((blocker) => blocker.id === id),
  );
  const prompt = !answer ? "Loading…" : choices.length > 0 ? "Choose a Task" : "No open Task to add";

  function add() {
    const chosen = choices.find(({ id }) => id === select.current?.value);
    if (!chosen) return select.current?.focus();
    // The added Task is no longer a choice, so the select goes back to its first option.
    setBlockers([...blockers, chosen]);
    setSaid(`Added ${chosen.title}`);
  }

  function remove(id: string) {
    setBlockers(blockers.filter((blocker) => blocker.id !== id));
    setSaid("");
    // The pressed button goes away with its Task.
    select.current?.focus();
  }

  return (
    <div className="flex flex-col gap-2">
      <Field label="Blocked by" problem={answer?.problem}>
        {(props) => (
          <div className="flex gap-2">
            {/* Choosing adds nothing yet: arrow keys choose every Task they pass. */}
            <select {...props} ref={select} name="blocker">
              <option value="">{answer?.problem ? "" : prompt}</option>
              {choices.map(({ id, title }) => (
                <option key={id} value={id}>
                  {title}
                </option>
              ))}
            </select>
            <Button className="shrink-0" onClick={add}>
              Add
            </Button>
          </div>
        )}
      </Field>
      <p role="status" className="sr-only">
        {said}
      </p>
      {answer?.problem && (
        <Button className="self-start" onClick={retry}>
          Try again
        </Button>
      )}
      {blockers.length > 0 && (
        <ul role="list" className="divide-y divide-line">
          {blockers.map(({ id, title }) => (
            <li key={id} className="flex items-start gap-2">
              <span className="min-w-0 flex-1 py-2.5 wrap-anywhere">{title}</span>
              <button
                type="button"
                aria-label={`Remove ${title}`}
                onClick={() => remove(id)}
                className="-mr-3 flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-lg text-muted hover:text-ink"
              >
                <X aria-hidden className="size-5" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
