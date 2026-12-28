import { afterEach, beforeEach, expect, test, vi } from "vitest";

vi.mock("@/components/shell/open-page", () => ({ openPage: vi.fn() }));

const MINUTE = 60_000;
const json = (body: unknown, status = 200) => Response.json(body, { status });

let answers: Record<string, () => Response>;
const apiCalls: Request[] = [];
let tokensFetched = 0;

beforeEach(() => {
  vi.resetModules();
  vi.useFakeTimers();
  apiCalls.length = 0;
  tokensFetched = 0;
  answers = {
    "/api/auth/get-session": () => json({ session: { id: "session-1" }, user: {} }),
    "/api/auth/token": () => json({ token: `token-${++tokensFetched}` }),
  };
  vi.stubGlobal("fetch", async (input: string | Request) => {
    if (typeof input === "string") return answers[input]();
    apiCalls.push(input);
    return answers.api?.() ?? json({});
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const load = async () => ({
  ...(await import("@/components/shell/api")),
  ...(await import("@/components/shell/open-page")),
});
const request = () => new Request("http://localhost/api/v1/profile");

test("each call carries the token and the Sign-in Session, and calls share one token", async () => {
  const { signedInFetch } = await load();
  await Promise.all([signedInFetch(request()), signedInFetch(request())]);
  expect(apiCalls.map((r) => [r.headers.get("authorization"), r.headers.get("x-sign-in-session")])).toEqual([
    ["Bearer token-1", "session-1"],
    ["Bearer token-1", "session-1"],
  ]);
});

test("a new token is fetched before the old one's 15 minutes are over", async () => {
  const { signedInFetch } = await load();
  await signedInFetch(request());
  vi.advanceTimersByTime(10 * MINUTE);
  await signedInFetch(request());
  vi.advanceTimersByTime(4 * MINUTE);
  await signedInFetch(request());
  expect(apiCalls.map((r) => r.headers.get("authorization"))).toEqual([
    "Bearer token-1",
    "Bearer token-1",
    "Bearer token-2",
  ]);
});

test("a 401 from the API opens the sign-in page", async () => {
  const { signedInFetch, openPage } = await load();
  answers.api = () => json({ detail: "Not signed in." }, 401);
  void signedInFetch(request());
  await vi.waitFor(() => expect(openPage).toHaveBeenCalledWith("/auth/sign-in"));
});

test("a browser that is no longer signed in opens the sign-in page without calling the API", async () => {
  const { signedInFetch, openPage } = await load();
  answers["/api/auth/get-session"] = () => json(null);
  answers["/api/auth/token"] = () => json({ code: "UNAUTHORIZED" }, 401);
  void signedInFetch(request());
  await vi.waitFor(() => expect(openPage).toHaveBeenCalledWith("/auth/sign-in"));
  expect(apiCalls).toEqual([]);
});

test("after sign-in could not be reached, the next call tries again", async () => {
  const { signedInFetch } = await load();
  const token = answers["/api/auth/token"];
  answers["/api/auth/token"] = () => json({ code: "NETWORK_REFUSED" }, 502);
  await expect(signedInFetch(request())).rejects.toThrow();
  answers["/api/auth/token"] = token;
  expect((await signedInFetch(request())).status).toBe(200);
});

test("a refusal becomes the API's sentence, and anything else a plain one", async () => {
  const { answerOf } = await load();
  const refused = { error: { detail: "That time zone is not known." }, response: json({}, 422) };
  const broken = { error: "Internal Server Error", response: json({}, 500) };
  expect(await answerOf(Promise.resolve(refused))).toEqual({ problem: "That time zone is not known." });
  expect((await answerOf(Promise.resolve(broken))).problem).toMatch(/Try again/);
  expect((await answerOf(Promise.reject(new TypeError("fetch failed")))).problem).toMatch(/connection/);
});
