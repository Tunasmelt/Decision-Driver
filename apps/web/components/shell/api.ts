import { createApiClient, type components } from "@howsure/api-client";
import { openPage } from "./open-page";

export type Profile = components["schemas"]["Profile"];
export type SignInSession = components["schemas"]["SignInSession"];

export const UNREACHABLE = "HowSure can’t be reached. Check your connection and try again.";
export const FAILED = "Something went wrong. Try again in a minute.";

type Credentials = { token: string; sessionId: string; renewAt: number };

// A token lasts 15 minutes. It lives only here, in memory.
const RENEW_AFTER = 13 * 60_000;
let known: Credentials | null = null;
let fetching: Promise<Credentials | null> | undefined;

async function fromSignIn(path: string) {
  const response = await fetch(`/api/auth/${path}`, { cache: "no-store" });
  if (response.status === 401) return null;
  if (!response.ok) throw new Error(`sign-in answered ${response.status}`);
  return response.json();
}

async function fetchCredentials(): Promise<Credentials | null> {
  const renewAt = Date.now() + RENEW_AFTER;
  const [signedIn, issued] = await Promise.all([fromSignIn("get-session"), fromSignIn("token")]);
  if (!signedIn?.session || !issued?.token) return null;
  return { token: issued.token, sessionId: signedIn.session.id, renewAt };
}

async function getCredentials(): Promise<Credentials | null> {
  if (known && Date.now() < known.renewAt) return known;
  fetching ??= fetchCredentials().finally(() => {
    fetching = undefined;
  });
  known = await fetching;
  return known;
}

function leave(): Promise<never> {
  openPage("/auth/sign-in");
  // Never settles: the page is about to go, and an answer now would only flash an error.
  return new Promise(() => {});
}

/** Sends a request to the API as the signed-in person. Opens the sign-in page if they no longer are. */
export async function signedInFetch(request: Request): Promise<Response> {
  const signedIn = await getCredentials();
  if (!signedIn) return leave();
  request.headers.set("Authorization", `Bearer ${signedIn.token}`);
  request.headers.set("X-Sign-In-Session", signedIn.sessionId);
  const response = await fetch(request);
  return response.status === 401 ? leave() : response;
}

export const api = createApiClient({ fetch: signedInFetch });

export type Answer<T> = { data: T; problem?: undefined } | { data?: undefined; problem: string };

/** Turns an API call into its data, or a sentence that says what went wrong. */
export async function answerOf<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<Answer<T>> {
  try {
    const { data, error, response } = await call;
    if (response.ok) return { data: data as T };
    const detail = (error as { detail?: unknown } | undefined)?.detail;
    return { problem: typeof detail === "string" ? detail : FAILED };
  } catch {
    return { problem: UNREACHABLE };
  }
}
