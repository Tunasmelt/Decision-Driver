import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { TaskList } from "@/app/tasks/task-list";
import { due, showEstimate, type Task } from "@/app/tasks/tasks";
import type * as Api from "@/components/shell/api";
import { api, UNREACHABLE } from "@/components/shell/api";
import { ProfileProvider } from "@/components/shell/profile";

vi.mock("@/components/shell/api", async (original) => ({
  ...(await original<typeof Api>()),
  api: { GET: vi.fn(), PATCH: vi.fn() },
}));

const GET = vi.mocked(api.GET) as unknown as ReturnType<typeof vi.fn>;
const PATCH = vi.mocked(api.PATCH) as unknown as ReturnType<typeof vi.fn>;
const ok = (data: unknown) => Promise.resolve({ data, response: new Response("{}") });

const task = (title: string, fields: Partial<Task> = {}): Task => ({
  id: title,
  created_at: "2026-12-01T09:00:00Z",
  parent_id: null,
  title,
  notes: null,
  due_date: null,
  due_time: null,
  estimate_minutes: null,
  priority: null,
  category: null,
  status: "todo",
  pinned: false,
  blocked_by: [],
  blocked: false,
  subtasks: [],
  ...fields,
});

let tasks: Task[];

beforeEach(() => {
  tasks = [task("Pay the rent"), task("Water the plants")];
  GET.mockReset().mockImplementation((path: string) =>
    ok(path === "/v1/profile" ? { time_zone: "Europe/Berlin" } : tasks),
  );
  PATCH.mockReset().mockImplementation(() => ok({}));
});

afterEach(cleanup);

const open = (show: "open" | "done" = "open") =>
  render(
    <ProfileProvider>
      <TaskList show={show} />
    </ProfileProvider>,
  );
const titles = () => screen.queryAllByRole("link").map((link) => link.textContent);
const box = (title: string) =>
  screen.findByRole("checkbox", { name: `Complete ${title}` }) as Promise<HTMLInputElement>;

test("completing a Task saves it and shows the list the API then gives", async () => {
  open();
  const pressed = await box("Pay the rent");
  pressed.focus();
  tasks = [tasks[1]];
  fireEvent.click(pressed);
  await vi.waitFor(() => expect(titles()).toEqual(["Water the plants"]));
  expect(PATCH.mock.calls).toEqual([
    ["/v1/tasks/{task_id}", { params: { path: { task_id: "Pay the rent" } }, body: { status: "done" } }],
  ]);
  expect(document.activeElement?.contains(screen.getByRole("list", { name: "Tasks" }))).toBe(true);
  expect(document.activeElement).not.toBe(document.body);
});

test("a Task is not shown as done while it is being saved, nor when saving fails", async () => {
  open();
  let fail = () => {};
  PATCH.mockImplementationOnce(() => new Promise((_, reject) => (fail = () => reject(new TypeError()))));
  fireEvent.click(await box("Pay the rent"));
  expect((await box("Pay the rent")).checked).toBe(false);
  fireEvent.click(await box("Pay the rent"));
  expect(PATCH).toHaveBeenCalledOnce();
  await act(async () => fail());
  expect((await box("Pay the rent")).checked).toBe(false);
  const [first, second] = screen.getAllByRole("listitem");
  expect(within(first).getByRole("alert").textContent).toBe(UNREACHABLE);
  expect(within(second).queryByRole("alert")).toBeNull();
});

test("the newest list wins when an older answer arrives late", async () => {
  open();
  await box("Pay the rent");
  const answers: ((tasks: Task[]) => void)[] = [];
  GET.mockImplementation(() => new Promise((resolve) => answers.push((data) => resolve(ok(data)))));
  fireEvent.click(screen.getByRole("button", { name: "Pin Pay the rent" }));
  fireEvent.click(screen.getByRole("button", { name: "Pin Water the plants" }));
  await vi.waitFor(() => expect(answers).toHaveLength(2));
  await act(async () => answers[1](tasks.map((t) => ({ ...t, pinned: true }))));
  await act(async () => answers[0](tasks));
  expect(screen.getAllByRole("button", { name: /^Unpin/ })).toHaveLength(2);
});

test("a Task shows what applies to it", async () => {
  tasks = [
    task("Plan the trip", {
      blocked: true,
      due_date: "2020-01-15",
      priority: 1,
      estimate_minutes: 90,
      subtasks: (["done", "todo", "done"] as const).map((status, n) => ({ id: `${n}`, title: `${n}`, status })),
    }),
    task("Bare"),
  ];
  open();
  await box("Bare");
  const [full, bare] = screen.getAllByRole("listitem");
  for (const text of ["Blocked", "Overdue · 15 Jan 2020", "Priority 1", "1 h 30 min", "2/3 done"])
    expect(within(full).getByText(text)).toBeTruthy();
  expect(bare.textContent).toBe("Bare");
});

test("the done list asks for done Tasks, and unticking one makes it to do again", async () => {
  tasks = [task("Pay the rent", { status: "done", due_date: "2020-01-15" })];
  open("done");
  expect((await box("Pay the rent")).checked).toBe(true);
  expect(GET).toHaveBeenCalledWith("/v1/tasks", { params: { query: { show: "done" } } });
  expect(screen.queryByText(/Overdue|Due/)).toBeNull();
  tasks = [];
  fireEvent.click(await box("Pay the rent"));
  expect(await screen.findByText("No done Tasks.")).toBeTruthy();
  expect(PATCH.mock.calls[0][1].body).toEqual({ status: "todo" });
});

test("due dates are judged and worded in the person's time zone", () => {
  const now = new Date("2026-12-30T22:30:00Z"); // 23:30 in Berlin, the next day in Kolkata.
  const on = (due_date: string, due_time: string | null = null, zone = "Europe/Berlin") =>
    due(task("x", { due_date, due_time }), now, zone);
  expect(on("2026-12-30")).toEqual({ when: "today", overdue: false });
  expect(on("2026-12-30", "23:29")).toEqual({ when: "today, 23:29", overdue: true });
  expect(on("2026-12-30", "23:31")).toEqual({ when: "today, 23:31", overdue: false });
  expect(on("2026-12-30", null, "Asia/Kolkata")).toEqual({ when: "yesterday", overdue: true });
  expect(on("2026-12-31")).toEqual({ when: "tomorrow", overdue: false });
  expect(on("2026-12-01")).toEqual({ when: "1 Dec", overdue: true });
  expect(on("2027-01-06")).toEqual({ when: "6 Jan 2027", overdue: false });
  expect(due(task("x"), now, "Europe/Berlin")).toBeUndefined();
  expect([5, 60, 125].map(showEstimate)).toEqual(["5 min", "1 h", "2 h 5 min"]);
});
