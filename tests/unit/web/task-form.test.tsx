import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { EditTask } from "@/app/tasks/[id]/edit/edit-task";
import { TaskForm } from "@/app/tasks/task-form";
import type * as Api from "@/components/shell/api";
import { api, UNREACHABLE } from "@/components/shell/api";

vi.mock("@/components/shell/api", async (original) => ({
  ...(await original<typeof Api>()),
  api: { GET: vi.fn(), PATCH: vi.fn(), POST: vi.fn() },
}));
const replace = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));

const GET = vi.mocked(api.GET) as unknown as ReturnType<typeof vi.fn>;
const PATCH = vi.mocked(api.PATCH) as unknown as ReturnType<typeof vi.fn>;
const POST = vi.mocked(api.POST) as unknown as ReturnType<typeof vi.fn>;
const ok = (data: unknown) => Promise.resolve({ data, response: new Response("{}") });
const refused = (detail: string) =>
  Promise.resolve({ error: { detail }, response: new Response("{}", { status: 422 }) });

const saved = {
  id: "venue",
  title: "Book the venue",
  notes: "# Venue\n\n- 80 people",
  due_date: "2031-03-10",
  due_time: "02:30",
  estimate_minutes: 45,
  priority: 2,
  category: "Events",
  status: "doing",
  blocked_by: [{ id: "quote", title: "Ask for a quote", status: "done" }],
};
const open = [
  { id: "venue", title: "Book the venue", status: "doing" },
  { id: "date", title: "Pick a date", status: "todo" },
];

beforeEach(() => {
  GET.mockReset().mockImplementation((path: string) => ok(path === "/v1/tasks" ? open : saved));
  PATCH.mockReset().mockImplementation(() => ok(saved));
  POST.mockReset().mockImplementation(() => ok(saved));
  replace.mockReset();
});

afterEach(cleanup);

const field = (label: string) => screen.getByLabelText(label) as HTMLInputElement;
const type = (label: string, value: string) => fireEvent.change(field(label), { target: { value } });
const save = () => fireEvent.click(screen.getByRole("button", { name: "Save" }));

test("a new Task is sent with every field, once, and then the list opens", async () => {
  render(<TaskForm />);
  type("Title", "  Book the venue ");
  type("Notes", "Line one\n    code\n");
  type("Due date", "2031-03-10");
  type("Due time", "02:30");
  type("Estimate (minutes)", "45");
  type("Priority", "2");
  type("Category", "Events");
  type("Status", "doing");
  await screen.findByRole("option", { name: "Pick a date" });
  type("Blocked by", "date");
  save();
  save();
  await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/tasks"));
  save();
  expect(POST.mock.calls).toEqual([
    [
      "/v1/tasks",
      {
        body: {
          title: "Book the venue",
          notes: "Line one\n    code\n",
          due_date: "2031-03-10",
          due_time: "02:30",
          estimate_minutes: 45,
          priority: 2,
          category: "Events",
          status: "doing",
          blocked_by: ["date"],
        },
      },
    ],
  ]);
});

test("what is wrong is said next to its field, which gets the focus, and nothing is sent", () => {
  render(<TaskForm />);
  save();
  expect(screen.getByRole("alert").textContent).toBe("Enter a title for the Task.");
  expect(document.activeElement).toBe(field("Title"));

  type("Title", "Book the venue");
  type("Due time", "02:30");
  type("Estimate (minutes)", "1.5");
  save();
  expect(screen.getAllByRole("alert").map((alert) => alert.textContent)).toEqual([
    "A due time needs a due date.",
    "Enter a whole number of minutes above 0.",
  ]);
  expect(document.activeElement).toBe(field("Due date"));

  type("Due time", "");
  type("Estimate (minutes)", "");
  // What a browser reports for a date with only the day filled in.
  Object.defineProperty(field("Due date"), "validity", { value: { badInput: true } });
  save();
  expect(screen.getByRole("alert").textContent).toBe("Finish the due date, or clear it.");
  expect(POST).not.toHaveBeenCalled();
});

test("a failed save says why and keeps everything that was typed", async () => {
  render(<TaskForm />);
  await screen.findByRole("option", { name: "Pick a date" });
  type("Title", "Paint");
  type("Notes", "Two coats");
  type("Blocked by", "date");
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  type("Blocked by", "venue");
  const failures = [
    [() => Promise.reject(new TypeError("fetch failed")), UNREACHABLE],
    [() => refused("A Task in the blocked-by list doesn't exist."), "A Task in the blocked-by list doesn't exist."],
  ] as const;
  for (const [fail, message] of failures) {
    POST.mockImplementationOnce(fail);
    save();
    expect(await screen.findByText(message)).toBeTruthy();
    expect([field("Title").value, field("Notes").value]).toEqual(["Paint", "Two coats"]);
    expect(screen.getByRole("button", { name: "Remove Pick a date" })).toBeTruthy();
    expect(field("Blocked by").value).toBe("venue");
  }
  expect(replace).not.toHaveBeenCalled();
});

test("editing shows the saved values and sends only what changed", async () => {
  render(<EditTask id="venue" />);
  await screen.findByLabelText("Title");
  const shown = ["Title", "Notes", "Due date", "Due time", "Estimate (minutes)", "Priority", "Category", "Status"];
  expect(shown.map((label) => field(label).value)).toEqual([
    "Book the venue",
    "# Venue\n\n- 80 people",
    "2031-03-10",
    "02:30",
    "45",
    "2",
    "Events",
    "doing",
  ]);
  await screen.findByRole("option", { name: "Pick a date" });
  // A Task can't block itself, so it is not offered.
  expect(within(field("Blocked by")).queryByRole("option", { name: "Book the venue" })).toBeNull();

  type("Due time", "");
  type("Blocked by", "date");
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  fireEvent.click(screen.getByRole("button", { name: "Remove Ask for a quote" }));
  expect(document.activeElement).toBe(field("Blocked by"));
  save();
  await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/tasks/venue"));
  expect(PATCH.mock.calls).toEqual([
    [
      "/v1/tasks/{task_id}",
      { params: { path: { task_id: "venue" } }, body: { due_time: null, blocked_by: ["date"] } },
    ],
  ]);
});

test("choosing a Task adds nothing until Add is pressed, and then it is said aloud", async () => {
  render(<TaskForm />);
  await screen.findByRole("option", { name: "Pick a date" });
  const add = () => fireEvent.click(screen.getByRole("button", { name: "Add" }));
  const said = () => screen.getByRole("status").textContent;
  add();
  expect(document.activeElement).toBe(field("Blocked by"));

  type("Blocked by", "venue");
  type("Blocked by", "date");
  expect(screen.queryByRole("button", { name: /^Remove/ })).toBeNull();
  expect(said()).toBe("");

  add();
  expect(screen.getAllByRole("button", { name: /^Remove/ })).toHaveLength(1);
  expect(screen.getByRole("button", { name: "Remove Pick a date" })).toBeTruthy();
  expect(said()).toBe("Added Pick a date");
  expect(field("Blocked by").value).toBe("");

  // Emptied, so that adding the same Task again is a change that is said again.
  fireEvent.click(screen.getByRole("button", { name: "Remove Pick a date" }));
  expect(said()).toBe("");
});

test("Save sends the added Tasks and the one that is chosen but not added yet", async () => {
  render(<TaskForm />);
  await screen.findByRole("option", { name: "Pick a date" });
  type("Title", "Paint");
  type("Blocked by", "venue");
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  type("Blocked by", "date");
  save();
  await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/tasks"));
  expect(POST.mock.calls[0][1].body.blocked_by).toEqual(["venue", "date"]);
});

test("when the open Tasks can't be loaded, the rest of the form still works", async () => {
  GET.mockImplementationOnce(() => Promise.reject(new TypeError("fetch failed")));
  render(<TaskForm />);
  type("Title", "Paint");
  fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("option", { name: "Pick a date" })).toBeTruthy();
  expect(field("Title").value).toBe("Paint");
});
