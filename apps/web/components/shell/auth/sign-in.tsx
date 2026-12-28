"use client";

import Link from "next/link";
import { openPage } from "../open-page";
import { signIn } from "./auth";
import { AuthForm, AuthHeading, emailField, linkStyle, passwordField } from "./auth-form";

export function SignIn({ notice }: { notice?: string }) {
  return (
    <>
      <AuthHeading>Sign in</AuthHeading>
      {notice && <p role="status">{notice}</p>}
      <AuthForm
        fields={[emailField, passwordField]}
        button="Sign in"
        submit={async ({ email, password }) => {
          const refused = await signIn(email, password);
          if (!refused) openPage("/today");
          return refused;
        }}
      />
      <div className="flex flex-wrap justify-between gap-x-6">
        <Link href="/auth/forgot-password" className={linkStyle}>
          Forgot password?
        </Link>
        <Link href="/auth/sign-up" className={linkStyle}>
          Create an account
        </Link>
      </div>
    </>
  );
}
