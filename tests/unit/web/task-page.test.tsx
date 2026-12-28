import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { TaskPage } from "@/app/tasks/[id]/task-page";
import type * as Api from "@/components/shell/api";
import { api, UNREACHABLE } from "@/components/shell/api";

vi.mock("@/components/shell/api", async (original) => ({
  ...(await original<typeof Api>()),
  api: { GET: vi.fn(), PATCH: vi.fn(), POST: vi.fn(), DELETE: vi.fn() },
}));
const replace = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }), usePathname: () => "/tasks/trip" }));

const mock = (method: unknown) => method as ReturnType<typeof vi.fn>;
const [GET, PATCH, POST, DELETE] = [api.GET, api.PATCH, api.POST, api.DELETE].map(mock);
const ok = (data: unknown) => Promise.resolve({ data, response: new Response("{}") });
const unreachable = () => Promise.reject(new TypeError("fetch failed"));

const trip = {
  id: "trip",
  parent_id: null as string | null,
  title: "Plan the trip",
  notes: null as string | null,
  due_date: null,
  due_time: null,
  estimate_minutes: null,
  priority: null,
  category: null,
  status: "todo",
  pinned: false,
  blocked: false,
  blocked_by: [],
  subtasks: [
    { id: "train", title: "Book a train", status: "done" },
    { id: "hotel", title: "Find a hotel", status: "todo" },
  ],
};
let saved: Record<string, typeof trip>;

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  saved = { trip };
  GET.mockReset().mockImplementation((path: string, options?: { params: { path: { task_id: string } } }) =>
    ok(path === "/v1/profile" ? { time_zone: "Europe/Berlin" } : saved[options!.params.path.task_id]),
  );
  PATCH.mockReset();
  POST.mockReset();
  DELETE.mockReset();
  replace.mockReset();
});

afterEach(cleanup);

const open = async (id = "trip") => {
  render(<TaskPage id={id} />);
  await screen.findByRole("link", { name: "Edit" });
};
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const box = (title: string) => screen.getByRole("checkbox", { name: `Complete ${title}` }) as HTMLInputElement;

test("notes are formatted, load no images, show no HTML and open links safely", async () => {
  const notes =
    "# Venue\n\n**Big** [map](https://example.com/map) [bad](javascript:alert(1))\n\n" +
    "![plan](https://example.com/x.png)\n\n<img src=x onerror=alert(1)><script>alert(1)</script>";
  saved = { trip: { ...trip, notes } };
  await open();
  expect(screen.getByRole("heading", { name: "Venue" }).tagName).toBe("H3");
  expect(screen.getByText("Big").tagName).toBe("STRONG");
  const map = screen.getByRole("link", { name: "map" });
  expect([map.getAttribute("target"), map.getAttribute("rel")]).toEqual(["_blank", "noopener noreferrer nofollow"]);
  expect(screen.getByText("bad").getAttribute("href")).toBeFalsy();
  expect(document.querySelector("main :is(img, script)")).toBeNull();
  expect(screen.getByText("plan")).toBeTruthy();
});

test("completing a Subtask shows only what was saved", async () => {
  await open();
  expect(screen.getByText("1/2 done")).toBeTruthy();
  PATCH.mockImplementationOnce(unreachable);
  await act(async () => fireEvent.click(box("Find a hotel")));
  expect(box("Find a hotel").checked).toBe(false);
  expect(screen.getByRole("alert").textContent).toBe(UNREACHABLE);

  PATCH.mockImplementationOnce(() => ok({ ...trip.subtasks[1], status: "done" }));
  await act(async () => fireEvent.click(box("Find a hotel")));
  expect(box("Find a hotel").checked).toBe(true);
  expect(screen.getByText("2/2 done")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a new Subtask joins the list, and its title is only cleared once it is saved", async () => {
  await open();
  const field = screen.getByLabelText("New Subtask") as HTMLInputElement;
  press("Add Subtask");
  expect(screen.getByRole("alert").textContent).toBe("Enter a title for the Subtask.");
  expect(POST).not.toHaveBeenCalled();

  fireEvent.change(field, { target: { value: "Pack a bag" } });
  POST.mockImplementationOnce(unreachable);
  await act(async () => press("Add Subtask"));
  expect(field.value).toBe("Pack a bag");
  expect(screen.getByRole("alert").textContent).toBe(UNREACHABLE);

  let answer = (_: unknown) => {};
  POST.mockImplementationOnce(() => new Promise((resolve) => (answer = resolve)));
  press("Add Subtask");
  fireEvent.change(field, { target: { value: "Buy a map" } });
  await act(async () => answer(await ok({ id: "bag", title: "Pack a bag", status: "todo" })));
  expect(POST).toHaveBeenLastCalledWith("/v1/tasks", { body: { title: "Pack a bag", parent_id: "trip" } });
  expect(box("Pack a bag").checked).toBe(false);
  expect(screen.getByText("1/3 done")).toBeTruthy();
  expect(field.value).toBe("Buy a map");
});

test("a Subtask's page leads to its Task and offers no Subtasks", async () => {
  saved = { trip, hotel: { ...trip, id: "hotel", parent_id: "trip", title: "Find a hotel", subtasks: [] } };
  await open("hotel");
  expect(screen.getByRole("link", { name: "Plan the trip" }).getAttribute("href")).toBe("/tasks/trip");
  expect(screen.queryByLabelText("New Subtask")).toBeNull();
  expect(screen.queryByText("Subtasks")).toBeNull();
});

test("dropping a Task shows the saved status, and a failure leaves it as it was", async () => {
  await open();
  PATCH.mockImplementationOnce(unreachable);
  await act(async () => press("Drop"));
  expect(screen.getByRole("alert").textContent).toBe(UNREACHABLE);
  expect(screen.getByText("To do")).toBeTruthy();

  PATCH.mockImplementationOnce(() => ok({ ...trip, status: "dropped" }));
  await act(async () => press("Drop"));
  expect(screen.getByText("Dropped")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Drop" })).toBeNull();
  expect(document.activeElement).toBe(screen.getByRole("link", { name: "Edit" }));
});

test("deleting names the Subtasks that go too, and opens the list only once it worked", async () => {
  await open();
  press("Delete");
  const dialog = screen.getByRole("dialog");
  expect(within(dialog).getByText(/This also deletes 2 Subtasks\./)).toBeTruthy();
  expect(DELETE).not.toHaveBeenCalled();

  DELETE.mockImplementationOnce(unreachable);
  await act(async () => press("Delete Task"));
  expect(within(dialog).getByRole("alert").textContent).toBe(UNREACHABLE);
  expect(replace).not.toHaveBeenCalled();

  DELETE.mockImplementationOnce(() => Promise.resolve({ response: new Response(null, { status: 204 }) }));
  await act(async () => press("Delete Task"));
  expect(replace).toHaveBeenCalledWith("/tasks");
});
