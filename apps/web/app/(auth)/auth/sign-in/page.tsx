import type { Metadata } from "next";
import { LINK_USED } from "@/components/shell/auth/auth";
import { SignIn } from "@/components/shell/auth/sign-in";

export const metadata: Metadata = { title: "Sign in" };

const notices = new Map([
  ["verified", "Your email is verified. Sign in to start."],
  ["reset", "Your new password is set. Sign in with it."],
  ["deleted", "Your account has been deleted."],
]);

export default async function SignInPage({ searchParams }: PageProps<"/auth/sign-in">) {
  const { notice, error } = await searchParams;
  // The sign-in service adds `error` when a link from an email no longer works.
  return <SignIn notice={error ? LINK_USED : notices.get(String(notice))} />;
}
