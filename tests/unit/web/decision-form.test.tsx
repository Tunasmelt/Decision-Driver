import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { EditDecision } from "@/app/decisions/[id]/edit/edit-decision";
import { DecisionForm } from "@/app/decisions/decision-form";
import { DecisionList } from "@/app/decisions/decision-list";
import type * as Api from "@/components/shell/api";
import { api, UNREACHABLE } from "@/components/shell/api";

vi.mock("@/components/shell/api", async (original) => ({
  ...(await original<typeof Api>()),
  api: { GET: vi.fn(), PATCH: vi.fn(), POST: vi.fn() },
}));
const replace = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));

const mock = (method: unknown) => method as ReturnType<typeof vi.fn>;
const [GET, PATCH, POST] = [api.GET, api.PATCH, api.POST].map(mock);
const ok = (data: unknown) => Promise.resolve({ data, response: new Response("{}") });

const saved = {
  id: "job",
  title: "Take the job?",
  objective: "Earn more",
  deadline: "2031-07-01",
  category: "work",
  importance: null,
  reversibility: "one-way",
};

beforeEach(() => {
  GET.mockReset().mockImplementation(() => ok(saved));
  PATCH.mockReset().mockImplementation(() => ok(saved));
  POST.mockReset().mockImplementation(() => ok(saved));
  replace.mockReset();
});
afterEach(cleanup);

const field = (label: string) => screen.getByLabelText(label) as HTMLInputElement;
const type = (label: string, value: string) => fireEvent.change(field(label), { target: { value } });
const save = () => fireEvent.click(screen.getByRole("button", { name: "Save" }));

test("a new Decision is sent once, and then it opens", async () => {
  render(<DecisionForm />);
  type("Title", " Take the job? ");
  type("Objective", "Earn more");
  type("Reversibility", "one-way");
  save();
  save();
  await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/decisions/job"));
  save();
  const body = {
    title: "Take the job?",
    objective: "Earn more",
    deadline: null,
    category: null,
    importance: null,
    reversibility: "one-way",
  };
  expect(POST.mock.calls).toEqual([["/v1/decisions", { body }]]);
});

test("what is missing is said next to its field, which gets the focus, and nothing is sent", () => {
  render(<DecisionForm />);
  save();
  expect(screen.getAllByRole("alert").map((alert) => alert.textContent)).toEqual([
    "Enter a title for the Decision.",
    "Enter an objective for the Decision.",
  ]);
  expect(document.activeElement).toBe(field("Title"));
  expect(POST).not.toHaveBeenCalled();
});

test("editing shows the saved values, sends only what changed, and keeps it when saving fails", async () => {
  render(<EditDecision id="job" />);
  await screen.findByLabelText("Title");
  const labels = ["Title", "Objective", "Deadline", "Category", "Importance", "Reversibility"];
  expect(labels.map((label) => field(label).value)).toEqual([
    "Take the job?",
    "Earn more",
    "2031-07-01",
    "work",
    "",
    "one-way",
  ]);
  type("Deadline", "");
  type("Importance", "high");
  PATCH.mockImplementationOnce(() => Promise.reject(new TypeError("fetch failed")));
  save();
  expect((await screen.findByRole("alert")).textContent).toBe(UNREACHABLE);
  expect(field("Importance").value).toBe("high");
  save();
  await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/decisions/job"));
  expect(PATCH).toHaveBeenLastCalledWith("/v1/decisions/{decision_id}", {
    params: { path: { decision_id: "job" } },
    body: { deadline: null, importance: "high" },
  });
});

test("the list links to each Decision, or says that there is none", async () => {
  GET.mockImplementationOnce(() => ok([saved]));
  render(<DecisionList />);
  const link = await screen.findByRole("link", { name: "Take the job?" });
  expect(link.getAttribute("href")).toBe("/decisions/job");
  expect(screen.getByRole("list", { name: "Decisions" }).textContent).toContain("Deadline 1 Jul 2031");
  cleanup();
  GET.mockImplementationOnce(() => ok([]));
  render(<DecisionList />);
  expect(await screen.findByText("No Decisions yet.")).toBeTruthy();
});
