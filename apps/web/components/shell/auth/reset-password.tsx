"use client";

import Link from "next/link";
import { openPage } from "../open-page";
import { LINK_USED, setNewPassword } from "./auth";
import { AuthForm, AuthHeading, linkStyle, newPasswordField } from "./auth-form";

/** `token` comes from the emailed link. It is missing when the sign-in service found the link expired or used. */
export function ResetPassword({ token }: { token?: string }) {
  return (
    <>
      <AuthHeading>Set a new password</AuthHeading>
      {token ? (
        <AuthForm
          fields={[{ ...newPasswordField, label: "New password" }]}
          button="Set new password"
          submit={async ({ password }) => {
            const refused = await setNewPassword(password, token);
            if (!refused) openPage("/auth/sign-in?notice=reset");
            return refused;
          }}
        />
      ) : (
        <p>{LINK_USED}</p>
      )}
      <Link href="/auth/forgot-password" className={linkStyle}>
        Send a new link
      </Link>
    </>
  );
}
