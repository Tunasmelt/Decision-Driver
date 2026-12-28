// @vitest-environment node
import { unstable_doesMiddlewareMatch as runsFor } from "next/experimental/testing/server";
import { NextRequest, NextResponse } from "next/server";
import { beforeEach, expect, test, vi } from "vitest";
import proxy, { config } from "@/proxy";

const { signInCheck } = vi.hoisted(() => ({ signInCheck: vi.fn() }));
vi.mock("@/lib/auth/server", () => ({ auth: { middleware: () => signInCheck } }));

const ORIGIN = "https://howsure.test";
const redirect = NextResponse.redirect(`${ORIGIN}/auth/sign-in`);

beforeEach(() => {
  signInCheck.mockReset().mockResolvedValue(redirect);
});

const ask = (path: string, method = "GET") => proxy(new NextRequest(`${ORIGIN}${path}`, { method }));

test.each([
  ["GET", "get-session"],
  ["GET", "token"],
  ["POST", "sign-in/email"],
  ["POST", "sign-up/email"],
  ["POST", "sign-out"],
  ["POST", "request-password-reset"],
  ["POST", "reset-password"],
  ["GET", "reset-password/aB3-_x9?callbackURL=%2Fauth%2Freset-password"],
  ["GET", "verify-email?token=a.b.c&callbackURL=%2Fauth%2Fsign-in"],
])("%s %s is passed on to the sign-in service", async (method, call) => {
  const response = await ask(`/api/auth/${call}`, method);
  expect(response.headers.get("x-middleware-next")).toBe("1");
  expect(signInCheck).not.toHaveBeenCalled();
});

test.each([
  "delete-user",
  "delete-user/callback?token=x",
  "update-user",
  "change-email",
  "change-password",
  "list-sessions",
  "sign-in",
  "sign-in/social",
  "sign-in/email/more",
  "get-session/",
  "GET-SESSION",
  "delete%2Duser",
  "%64elete-user",
  "reset-password/",
  "reset-password/a/b",
  "reset-password/..%2Fdelete-user",
  "reset-password/%2E%2E%2Fdelete-user",
  "get-session/../delete-user",
  "",
])("/api/auth/%s is not found", async (call) => {
  for (const method of ["GET", "POST"]) {
    expect((await ask(`/api/auth/${call}`, method)).status).toBe(404);
  }
  expect(signInCheck).not.toHaveBeenCalled();
});

test("writing /api/auth in another way does not get around the list", async () => {
  for (const path of ["/%61pi/auth/delete-user", "/api%2Fauth/delete-user", "/api/auth", "/api/auth/%"]) {
    expect((await ask(path, "POST")).status, path).toBe(404);
  }
  expect(signInCheck).not.toHaveBeenCalled();
});

test("signed-in pages are still left to the sign-in check", async () => {
  for (const path of ["/today", "/tasks", "/decisions/1", "/ledger", "/settings", "/%74oday"]) {
    expect(await ask(path)).toBe(redirect);
  }
  expect(signInCheck).toHaveBeenCalledTimes(6);
});

test("the proxy runs for sign-in calls and signed-in pages, and nothing else", () => {
  const runs = (url: string) => runsFor({ config, url });
  for (const url of ["/api/auth/delete-user", "/api/auth/sign-in/email", "/today", "/settings/x"])
    expect(runs(url), url).toBe(true);
  for (const url of ["/", "/auth/sign-in", "/api/v1/profile", "/manifest.webmanifest", "/icon-192.png"])
    expect(runs(url), url).toBe(false);
});
