"use client";

import Link from "next/link";
import { useState } from "react";
import { signUp } from "./auth";
import {
  AuthForm,
  AuthHeading,
  CheckYourEmail,
  emailField,
  linkStyle,
  nameField,
  newPasswordField,
} from "./auth-form";

export function SignUp() {
  const [sentTo, setSentTo] = useState<string>();

  return (
    <>
      {sentTo ? (
        <CheckYourEmail>
          If {sentTo} is new to HowSure, a link to verify it is on its way. Open the link, then sign in.
        </CheckYourEmail>
      ) : (
        <>
          <AuthHeading>Create your account</AuthHeading>
          <AuthForm
            fields={[nameField, emailField, newPasswordField]}
            button="Create account"
            submit={async ({ name, email, password }) => {
              const refused = await signUp(name, email, password);
              if (!refused) setSentTo(email);
              return refused;
            }}
          />
        </>
      )}
      <p className="flex flex-wrap items-center gap-x-2">
        Already have an account?
        <Link href="/auth/sign-in" className={linkStyle}>
          Sign in
        </Link>
      </p>
    </>
  );
}
