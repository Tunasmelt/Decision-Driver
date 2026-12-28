import type { components } from "@howsure/api-client";
import { answerOf, api, type Answer } from "@/components/shell/api";

export type Task = components["schemas"]["Task"];
export type TaskInShort = components["schemas"]["TaskInShort"];
export type Status = Task["status"];

export const statuses: Record<Status, string> = {
  todo: "To do",
  doing: "Doing",
  done: "Done",
  dropped: "Dropped",
};

export const shows = { open: "Open", done: "Done", dropped: "Dropped" } as const;
export type Show = keyof typeof shows;

export const isOpen = ({ status }: { status: Status }) => status === "todo" || status === "doing";

export const listTasks = (show: Show) => answerOf(api.GET("/v1/tasks", { params: { query: { show } } }));

export const getTask = (id: string) =>
  answerOf(api.GET("/v1/tasks/{task_id}", { params: { path: { task_id: id } } }));

export const changeTask = (id: string, changes: components["schemas"]["TaskChanges"]) =>
  answerOf(api.PATCH("/v1/tasks/{task_id}", { params: { path: { task_id: id } }, body: changes }));

/** Adds the moment of the answer, which decides what is overdue. */
export async function withTime<T>(asked: Promise<Answer<T>>): Promise<Answer<{ data: T; now: Date }>> {
  const { data, problem } = await asked;
  return problem === undefined ? { data: { data: data as T, now: new Date() } } : { problem };
}

/** "2/3 done", or nothing for a Task without Subtasks. */
export const progress = ({ subtasks }: Pick<Task, "subtasks">) =>
  subtasks.length > 0 && `${subtasks.filter(({ status }) => status === "done").length}/${subtasks.length} done`;

export function showEstimate(minutes: number) {
  const [hours, rest] = [Math.floor(minutes / 60), minutes % 60];
  return [hours && `${hours} h`, rest && `${rest} min`].filter(Boolean).join(" ");
}

const dayAfter = (day: string, days: number) => {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
};

/** When a Task is due, in words, and whether that has passed. Undefined for a Task without a due date. */
export function due(task: Pick<Task, "due_date" | "due_time" | "status">, now: Date, timeZone: string) {
  const { due_date: date, due_time: time } = task;
  if (!date) return undefined;
  // Swedish writes dates and times the way the API does, so they can be compared as text.
  const [today, clock] = new Intl.DateTimeFormat("sv-SE", { dateStyle: "short", timeStyle: "short", timeZone })
    .format(now)
    .split(" ");
  const near = { [dayAfter(today, -1)]: "yesterday", [today]: "today", [dayAfter(today, 1)]: "tomorrow" };
  const day =
    near[date] ??
    new Intl.DateTimeFormat("en-GB", {
      day: "numeric",
      month: "short",
      year: date.slice(0, 4) === today.slice(0, 4) ? undefined : "numeric",
      timeZone: "UTC",
    }).format(new Date(`${date}T00:00:00Z`));
  return {
    when: time ? `${day}, ${time}` : day,
    overdue: isOpen(task) && (date < today || (date === today && !!time && time <= clock)),
  };
}
