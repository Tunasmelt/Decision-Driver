"use client";

import Link from "next/link";
import { useState } from "react";
import { sendResetLink } from "./auth";
import { AuthForm, AuthHeading, CheckYourEmail, emailField, linkStyle } from "./auth-form";

export function ForgotPassword() {
  const [sentTo, setSentTo] = useState<string>();

  return (
    <>
      {sentTo ? (
        <CheckYourEmail>
          If {sentTo} has an account, a link to set a new password is on its way.
        </CheckYourEmail>
      ) : (
        <>
          <AuthHeading>Reset your password</AuthHeading>
          <p>Enter your email and we’ll send you a link to set a new one.</p>
          <AuthForm
            fields={[emailField]}
            button="Send reset link"
            submit={async ({ email }) => {
              const refused = await sendResetLink(email);
              if (!refused) setSentTo(email);
              return refused;
            }}
          />
        </>
      )}
      <Link href="/auth/sign-in" className={linkStyle}>
        Back to sign in
      </Link>
    </>
  );
}
