import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { DecisionPage } from "@/app/decisions/[id]/decision-page";
import type * as Api from "@/components/shell/api";
import { api, UNREACHABLE } from "@/components/shell/api";

vi.mock("@/components/shell/api", async (original) => ({
  ...(await original<typeof Api>()),
  api: { GET: vi.fn(), PATCH: vi.fn(), POST: vi.fn(), PUT: vi.fn(), DELETE: vi.fn() },
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({}), usePathname: () => "/decisions/home" }));

const mock = (method: unknown) => method as ReturnType<typeof vi.fn>;
const [GET, PATCH, POST, PUT, DELETE] = [api.GET, api.PATCH, api.POST, api.PUT, api.DELETE].map(mock);
const ok = (data: unknown) => Promise.resolve({ data, response: new Response("{}") });
const unreachable = () => Promise.reject(new TypeError("fetch failed"));
const refused = (status: number, detail: string) =>
  Promise.resolve({ error: { detail }, response: new Response("{}", { status }) });

/** An answer that comes when the test says so. */
function later() {
  let give = (_: unknown) => {};
  const answer = new Promise((resolve) => (give = resolve));
  return { answer: () => answer, give: (given: unknown) => act(async () => give(await given)) };
}

type Item = { id: string; section: string; text: string; likelihood: string | null; impact: string | null };
const item = (id: string, section: string, text: string): Item & { edited: boolean } => ({
  id,
  section,
  text,
  likelihood: section === "risk" ? "medium" : null,
  impact: section === "risk" ? "high" : null,
  edited: false,
});
const option = (id: string, name: string, analysis: Item[] = []) => ({
  id,
  name,
  description: null,
  rough_cost: null,
  rough_time: null,
  is_wait: false,
  option_score: null as number | null,
  analysis,
});
const criterion = (id: string, name: string, weight = 3) => ({ id, name, weight });
const home = {
  id: "home",
  title: "Where to live",
  objective: "A home for five years",
  deadline: null,
  category: null,
  importance: null,
  reversibility: null,
  status: "open",
  created_at: "2031-01-01T00:00:00Z",
  wait_option: false,
  options: [option("flat", "Flat"), option("house", "House")],
  criteria: [criterion("cost", "Cost"), criterion("space", "Space")],
  scores: [] as unknown[],
  result: { best: [] as string[], changes: [] as unknown[] },
};
const weighing = (weight: number) => ({ ...home, criteria: [criterion("cost", "Cost", weight), home.criteria[1]] });

let saved: typeof home;
beforeEach(() => {
  saved = home;
  for (const method of [GET, PATCH, POST, PUT, DELETE]) method.mockReset();
  GET.mockImplementation((path: string) => ok(path === "/v1/profile" ? { time_zone: "Europe/Berlin" } : saved));
});
afterEach(cleanup);

const open = async (decision = home) => {
  saved = decision;
  render(<DecisionPage id="home" />);
  await screen.findByRole("heading", { name: "Where to live" });
};
const region = (name: string) => within(screen.getByRole("region", { name }));
const button = (name: string) => screen.getByRole("button", { name });
const press = (name: string) =>
  act(async () => {
    button(name).focus();
    fireEvent.click(button(name));
  });
const select = (name: string) => screen.getByRole("combobox", { name }) as HTMLSelectElement;
const choose = (name: string, value: string) =>
  act(async () => void fireEvent.change(select(name), { target: { value } }));
const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const focused = () => document.activeElement;
const alerts = () => screen.queryAllByRole("alert").map((alert) => alert.textContent);

test("quick choices end with the last one, and those that waited are never sent", async () => {
  await open();
  const [first, last] = [later(), later()];
  PATCH.mockImplementationOnce(first.answer).mockImplementationOnce(last.answer);
  await choose("Weight of Cost", "4");
  await choose("Weight of Cost", "5");
  await choose("Weight of Cost", "1");
  expect(select("Weight of Cost").value).toBe("1");
  expect(PATCH).toHaveBeenCalledTimes(1);

  await first.give(ok(weighing(4)));
  expect(select("Weight of Cost").value).toBe("1");
  await last.give(ok(weighing(1)));
  expect(select("Weight of Cost").value).toBe("1");
  expect(PATCH.mock.calls.map(([, { body }]) => body)).toEqual([{ weight: 4 }, { weight: 1 }]);
});

test("changes in two places go one after the other, so the last answer holds both", async () => {
  await open();
  const weight = later();
  PATCH.mockImplementationOnce(weight.answer);
  const score = { option_id: "flat", criterion_id: "cost", score: 4, reason: null, by: "user" };
  PUT.mockImplementationOnce(() => ok({ ...weighing(5), scores: [score] }));
  await choose("Weight of Cost", "5");
  await choose("Flat, Cost", "4");
  expect(PUT).not.toHaveBeenCalled();
  await weight.give(ok(weighing(5)));
  expect([select("Weight of Cost").value, select("Flat, Cost").value]).toEqual(["5", "4"]);
  expect(PUT.mock.calls[0][1].body).toEqual({ score: 4 });
});

test("a choice that can't be saved shows the saved value again and says why", async () => {
  await open();
  PUT.mockImplementationOnce(unreachable);
  await choose("House, Space", "2");
  expect(select("House, Space").value).toBe("");
  expect(alerts()).toEqual([UNREACHABLE]);

  PUT.mockImplementationOnce(() => ok(home));
  await choose("House, Space", "");
  expect(PUT.mock.calls[1][1].body).toEqual({ score: null });
  expect(alerts()).toEqual([]);
});

test("a new Option keeps what was typed until it is saved", async () => {
  await open();
  await press("Add Option");
  expect(alerts()).toEqual(["Enter a name for the Option."]);
  expect(focused()).toBe(screen.getByLabelText("Option name"));

  type("Option name", "Boat");
  type("Rough cost", "Much");
  POST.mockImplementationOnce(() => refused(422, "A Decision can have 6 Options at most."));
  await press("Add Option");
  expect(alerts()).toEqual(["A Decision can have 6 Options at most."]);
  expect((screen.getByLabelText("Option name") as HTMLInputElement).value).toBe("Boat");

  POST.mockImplementationOnce(() => ok({ ...home, options: [...home.options, option("boat", "Boat")] }));
  await press("Add Option");
  expect(button("Delete Boat")).toBeTruthy();
  expect((screen.getByLabelText("Rough cost") as HTMLInputElement).value).toBe("");
});

test("editing an Option sends only what changed, and then the focus stays with it", async () => {
  await open();
  await press("Edit Flat");
  const form = within(screen.getByRole("form", { name: "Edit Flat" }));
  expect(focused()).toBe(form.getByLabelText("Option name"));
  fireEvent.change(form.getByLabelText("Rough time"), { target: { value: "2 weeks" } });
  const flat = { ...option("flat", "Flat"), rough_time: "2 weeks" };
  PATCH.mockImplementationOnce(() => ok({ ...home, options: [flat, home.options[1]] }));
  await act(async () => fireEvent.click(form.getByRole("button", { name: "Save" })));
  expect(PATCH.mock.calls[0][1].body).toEqual({ rough_time: "2 weeks" });
  expect(screen.getByText("Time: 2 weeks")).toBeTruthy();
  expect(focused()).toBe(button("Edit Flat").closest("li"));
});

test("after deleting, the focus goes to the next entry, the one before, and then the heading", async () => {
  await open();
  DELETE.mockImplementationOnce(() => ok({ ...home, criteria: [home.criteria[1]] }));
  await press("Delete Cost");
  expect(focused()).toBe(button("Delete Space").closest("li"));
  DELETE.mockImplementationOnce(() => ok({ ...home, criteria: [] }));
  await press("Delete Space");
  expect(focused()).toBe(screen.getByRole("heading", { name: "Criteria" }));

  DELETE.mockImplementationOnce(() => ok({ ...home, options: [home.options[0]] }));
  await press("Delete House");
  expect(focused()).toBe(button("Delete Flat").closest("li"));
});

test("suggestions are drafts that can be accepted or dismissed", async () => {
  await open();
  const suggestions = ["Light", "cost", "Quiet"].map((name) => ({ name, reason: `<b>${name}</b> *matters*` }));
  POST.mockImplementationOnce(() => ok({ suggestions }));
  await press("Suggest Criteria");
  // One with the name of a Criterion is left out.
  const drafts = () => screen.queryAllByRole("button", { name: /^Accept/ }).map((b) => b.getAttribute("aria-label"));
  expect(drafts()).toEqual(["Accept Light", "Accept Quiet"]);
  expect(screen.getByText("<b>Light</b> *matters*")).toBeTruthy();

  POST.mockImplementationOnce(unreachable);
  await press("Accept Light");
  expect(alerts()).toEqual([UNREACHABLE]);
  POST.mockImplementationOnce(() => ok({ ...home, criteria: [...home.criteria, criterion("light", "Light")] }));
  await press("Accept Light");
  expect(POST.mock.lastCall![1].body).toEqual({ name: "Light" });
  expect(drafts()).toEqual(["Accept Quiet"]);
  expect(focused()).toBe(button("Accept Quiet").closest("li"));
  await press("Dismiss Quiet");
  expect(drafts()).toEqual([]);
  expect(focused()).toBe(screen.getByRole("heading", { name: "Criteria" }));
});

test("an analysis that ends after a change shows both, and a second press asks nothing", async () => {
  await open();
  const analysis = later();
  POST.mockImplementationOnce(analysis.answer);
  await press("Analyse Options");
  await press("Analysing Options…");
  expect(POST).toHaveBeenCalledTimes(1);
  expect(region("Analysis").getByRole("status").textContent).toMatch(/^AI is at work/);

  PATCH.mockImplementationOnce(() => ok(weighing(5)));
  await choose("Weight of Cost", "5");
  const analysed = (from: typeof home) => ({
    ...from,
    options: [option("flat", "Flat", [item("light", "pro", "**Much** light")]), home.options[1]],
  });
  saved = analysed(weighing(5));
  await analysis.give(ok(analysed(home)));
  expect(select("Weight of Cost").value).toBe("5");
  expect(screen.getByText("**Much** light")).toBeTruthy();
  expect(region("Analysis").getByRole("status").textContent).toBe("The analysis is ready.");
});

test("the Analysis says what stays and that empty scores are filled in", async () => {
  await open();
  expect(
    region("Analysis").getByText(
      /What you edit and the scores you fill in stay when you analyse again\. Empty scores are filled in\.$/,
    ),
  ).toBeTruthy();
});

test("AI problems are said where the button is, and nothing else changes", async () => {
  await open();
  POST.mockImplementationOnce(() => refused(429, "AI is available again tomorrow."));
  await press("Analyse Options");
  expect(region("Analysis").getByRole("alert").textContent).toBe("AI is available again tomorrow.");
  expect(region("Analysis").getByRole("status").textContent).toBe("");
  POST.mockImplementationOnce(() => refused(503, "AI is not available right now."));
  await press("Suggest Criteria");
  expect(region("Criteria").getByRole("alert").textContent).toBe("AI is not available right now.");
});

test("an item that a new analysis replaces while it is edited keeps what was typed", async () => {
  const having = (...items: Item[]) => ({ ...home, options: [option("flat", "Flat", items), home.options[1]] });
  await open(having(item("old", "risk", "Damp")));
  await press("Edit Damp");
  type("Text", "Damp walls");
  POST.mockImplementationOnce(() => ok(having(item("new", "risk", "Noise"))));
  await press("Analyse Options");
  expect(button("Edit Noise")).toBeTruthy();
  expect((screen.getByLabelText("Text") as HTMLTextAreaElement).value).toBe("Damp walls");
  expect(alerts()[0]).toMatch(/^A new analysis replaced this item/);
  await press("Close");
  expect(screen.queryByLabelText("Text")).toBeNull();
  expect(focused()).toBe(button("Edit Noise").closest("li"));
});

test("editing an item sends only what changed", async () => {
  const having = (text: string) => ({
    ...home,
    options: [option("flat", "Flat", [item("damp", "risk", text)]), home.options[1]],
  });
  await open(having("Damp"));
  await press("Edit Damp");
  type("Text", " ");
  await press("Save");
  expect(alerts()).toEqual(["Enter a text for the item."]);
  type("Text", "Damp walls");
  type("Likelihood", "low");
  PATCH.mockImplementationOnce(() => ok(having("Damp walls")));
  await press("Save");
  expect(PATCH.mock.calls[0][1].body).toEqual({ text: "Damp walls", likelihood: "low" });
  expect(focused()).toBe(button("Edit Damp walls").closest("li"));
});
