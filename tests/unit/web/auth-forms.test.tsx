import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ForgotPassword } from "@/components/shell/auth/forgot-password";
import { ResetPassword } from "@/components/shell/auth/reset-password";
import { SignIn } from "@/components/shell/auth/sign-in";
import { SignUp } from "@/components/shell/auth/sign-up";
import { openPage } from "@/components/shell/open-page";

vi.mock("@/components/shell/open-page", () => ({ openPage: vi.fn() }));

let answer: () => Response;
const sent: { path: string; body: Record<string, string> }[] = [];

beforeEach(() => {
  sent.length = 0;
  vi.mocked(openPage).mockClear();
  answer = () => Response.json({});
  vi.stubGlobal("fetch", async (path: string, init: RequestInit) => {
    sent.push({ path, body: JSON.parse(String(init.body)) });
    return answer();
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const refuse = (code: string, status: number) => () => Response.json({ code, message: "raw" }, { status });
const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const typed = (label: string) => (screen.getByLabelText(label) as HTMLInputElement).value;

function fillSignUp() {
  type("Name", "Robin Vale");
  type("Email", " robin@example.com ");
  type("Password", "a-long-enough-password");
  press("Create account");
}

test("signing in opens Today", async () => {
  render(<SignIn />);
  type("Email", "robin@example.com");
  type("Password", "secret");
  press("Sign in");
  await vi.waitFor(() => expect(openPage).toHaveBeenCalledWith("/today"));
  expect(sent).toEqual([
    { path: "/api/auth/sign-in/email", body: { email: "robin@example.com", password: "secret" } },
  ]);
});

test("a refused sign-in says so next to the password and keeps what was typed", async () => {
  answer = refuse("INVALID_EMAIL_OR_PASSWORD", 401);
  render(<SignIn />);
  type("Email", "robin@example.com");
  type("Password", "wrong");
  press("Sign in");
  const message = await screen.findByRole("alert");
  expect(message.textContent).toMatch(/don’t match/);
  expect(screen.getByLabelText("Password").getAttribute("aria-describedby")).toContain(message.id);
  expect([typed("Email"), typed("Password")]).toEqual(["robin@example.com", "wrong"]);
  expect(openPage).not.toHaveBeenCalled();
});

test("missing and malformed fields are named without asking the sign-in service", async () => {
  render(<SignIn />);
  type("Email", "robin");
  press("Sign in");
  expect((await screen.findAllByRole("alert")).map((a) => a.textContent)).toEqual([
    "Enter an email address such as name@example.com.",
    "Enter your password.",
  ]);
  expect(sent).toEqual([]);
});

test("signing up shows the same page for a new and a taken email", async () => {
  const pages = [];
  for (const each of [() => Response.json({}), refuse("USER_ALREADY_EXISTS_USE_ANOTHER_EMAIL", 422)]) {
    answer = each;
    const { container } = render(<SignUp />);
    fillSignUp();
    await screen.findByRole("heading", { name: "Check your email" });
    pages.push(container.textContent);
    cleanup();
  }
  expect(pages[0]).toBe(pages[1]);
  expect(sent[0].body).toMatchObject({ name: "Robin Vale", email: "robin@example.com" });
});

test("a password the sign-in service finds too short is explained next to it", async () => {
  answer = refuse("PASSWORD_TOO_SHORT", 400);
  render(<SignUp />);
  fillSignUp();
  expect((await screen.findByRole("alert")).textContent).toBe("Use at least 8 characters.");
});

test("asking for a reset link sends it back to this web app", async () => {
  render(<ForgotPassword />);
  type("Email", "robin@example.com");
  press("Send reset link");
  await screen.findByRole("heading", { name: "Check your email" });
  expect(sent[0]).toEqual({
    path: "/api/auth/request-password-reset",
    body: { email: "robin@example.com", redirectTo: `${window.location.origin}/auth/reset-password` },
  });
});

test("a used reset link is explained, and a good one leads to signing in", async () => {
  answer = refuse("INVALID_TOKEN", 400);
  render(<ResetPassword token="abc" />);
  type("New password", "a-brand-new-password");
  press("Set new password");
  expect((await screen.findByRole("alert")).textContent).toMatch(/expired or was already used/);
  answer = () => Response.json({ status: true });
  press("Set new password");
  await vi.waitFor(() => expect(openPage).toHaveBeenCalledWith("/auth/sign-in?notice=reset"));
  expect(sent.at(-1)?.body).toEqual({ newPassword: "a-brand-new-password", token: "abc" });
});
