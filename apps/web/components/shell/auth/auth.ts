import { FAILED, UNREACHABLE } from "../api";

/** What is wrong, by field name. `form` is for what no single field is about. */
export type Problems = Record<string, string>;

export const LINK_USED = "This link has expired or was already used.";

const refusals = new Map<string, Problems>([
  ["INVALID_EMAIL_OR_PASSWORD", { password: "That email and password don’t match." }],
  ["EMAIL_NOT_VERIFIED", { form: "Open the link we emailed you to verify your address, then sign in." }],
  ["INVALID_EMAIL", { email: "Enter an email address such as name@example.com." }],
  ["PASSWORD_TOO_SHORT", { password: "Use at least 8 characters." }],
  ["PASSWORD_TOO_LONG", { password: "Use a shorter password." }],
  ["INVALID_TOKEN", { form: LINK_USED }],
]);

/** Asks the sign-in service for something. Null means it was done. */
async function ask(path: string, body: Record<string, string>): Promise<Problems | null> {
  let response: Response;
  try {
    response = await fetch(`/api/auth/${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    return { form: UNREACHABLE };
  }
  if (response.ok) return null;
  if (response.status === 429) return { form: "Too many tries. Wait a minute and try again." };
  const code: string = await response.json().then(
    (refusal) => refusal?.code ?? "",
    () => "",
  );
  // Depending on its settings, the sign-in service may say that an email is taken. That stays between us.
  if (code.startsWith("USER_ALREADY_EXISTS")) return null;
  return refusals.get(code) ?? { form: FAILED };
}

export const signIn = (email: string, password: string) => ask("sign-in/email", { email, password });

export const signUp = (name: string, email: string, password: string) =>
  ask("sign-up/email", {
    name,
    email,
    password,
    callbackURL: `${window.location.origin}/auth/sign-in?notice=verified`,
  });

export const sendResetLink = (email: string) =>
  ask("request-password-reset", { email, redirectTo: `${window.location.origin}/auth/reset-password` });

export const setNewPassword = (newPassword: string, token: string) =>
  ask("reset-password", { newPassword, token });

/** Ends this browser's Sign-in Session and clears its cookies. */
export const signOut = () => ask("sign-out", {});
