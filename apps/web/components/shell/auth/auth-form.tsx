"use client";

import { useState, type ReactNode, type SubmitEvent } from "react";
import { Button, Field, Problem } from "../form";
import type { Problems } from "./auth";

type AuthField = {
  name: string;
  label: string;
  type: "text" | "email" | "password";
  autoComplete: string;
  missing: string;
  hint?: string;
};

export const nameField: AuthField = {
  name: "name",
  label: "Name",
  type: "text",
  autoComplete: "name",
  missing: "Enter your name.",
};

export const emailField: AuthField = {
  name: "email",
  label: "Email",
  type: "email",
  autoComplete: "email",
  missing: "Enter your email.",
};

export const passwordField: AuthField = {
  name: "password",
  label: "Password",
  type: "password",
  autoComplete: "current-password",
  missing: "Enter your password.",
};

export const newPasswordField: AuthField = {
  ...passwordField,
  autoComplete: "new-password",
  missing: "Choose a password.",
  hint: "At least 8 characters",
};

function check(fields: AuthField[], values: Record<string, string>): Problems {
  const problems: Problems = {};
  for (const { name, type, missing } of fields) {
    if (!values[name]) problems[name] = missing;
    else if (type === "email" && !/^\S+@\S+\.\S+$/.test(values[name]))
      problems[name] = "Enter an email address such as name@example.com.";
  }
  return problems;
}

/** `submit` gets the values by field name and gives back what is wrong, or null when it is done. */
export function AuthForm({
  fields,
  button,
  submit,
}: {
  fields: AuthField[];
  button: string;
  submit: (values: Record<string, string>) => Promise<Problems | null>;
}) {
  const [problems, setProblems] = useState<Problems>({});
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const typed = new FormData(event.currentTarget);
    const values: Record<string, string> = {};
    for (const { name, type } of fields) {
      const value = String(typed.get(name) ?? "");
      values[name] = type === "password" ? value : value.trim();
    }
    const found = check(fields, values);
    setProblems(found);
    if (Object.keys(found).length > 0) return;
    setBusy(true);
    const refused = await submit(values);
    if (!refused) return; // The page is about to change.
    setProblems(refused);
    setBusy(false);
  }

  return (
    // Without method="post", a form sent before the scripts have loaded would put the password in the address.
    <form method="post" noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
      {fields.map(({ name, label, type, autoComplete, hint }) => (
        <Field key={name} label={label} hint={hint} problem={problems[name]}>
          {(control) => <input {...control} name={name} type={type} autoComplete={autoComplete} />}
        </Field>
      ))}
      {problems.form && <Problem>{problems.form}</Problem>}
      <Button type="submit" look="primary" busy={busy}>
        {button}
      </Button>
    </form>
  );
}

export function AuthHeading({ children }: { children: ReactNode }) {
  return <h1 className="text-2xl font-semibold tracking-tight">{children}</h1>;
}

/** Replaces a form once its email is on the way. The heading takes the focus, so screen readers announce it. */
export function CheckYourEmail({ children }: { children: ReactNode }) {
  return (
    <>
      <h1
        ref={(heading) => heading?.focus()}
        tabIndex={-1}
        className="text-2xl font-semibold tracking-tight outline-none"
      >
        Check your email
      </h1>
      <p className="wrap-anywhere">{children}</p>
    </>
  );
}

export const linkStyle =
  "inline-flex min-h-11 items-center font-medium text-accent underline underline-offset-4 hover:no-underline";
