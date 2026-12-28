"use client";

import { useId, useRef, useState, type SubmitEvent } from "react";
import { answerOf, api } from "@/components/shell/api";
import { signOut } from "@/components/shell/auth/auth";
import { Button, Field } from "@/components/shell/form";
import { openPage } from "@/components/shell/open-page";

export function DeleteAccount() {
  const dialog = useRef<HTMLDialogElement>(null);
  const headingId = useId();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();

  async function onSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const email = String(new FormData(event.currentTarget).get("confirm_email") ?? "").trim();
    if (!email) {
      setProblem("Type the email of this account to delete it.");
      return;
    }
    setBusy(true);
    setProblem(undefined);
    const deleted = await answerOf(api.POST("/v1/account/deletion", { body: { confirm_email: email } }));
    if (deleted.problem) {
      setProblem(deleted.problem);
      setBusy(false);
      return;
    }
    // The account is gone already. This only clears the cookies, so whether it works no longer matters.
    await signOut();
    openPage("/auth/sign-in?notice=deleted");
  }

  return (
    <>
      <Button className="text-danger" onClick={() => dialog.current?.showModal()}>
        Delete account
      </Button>
      <dialog
        ref={dialog}
        aria-labelledby={headingId}
        // Once deletion is sent it can't be cancelled, so nothing may look as if it was. Chrome closes on a
        // second Escape even when onCancel says no, so it needs closedby. Other browsers may not know closedby.
        closedby={busy ? "none" : undefined}
        onCancel={(event) => busy && event.preventDefault()}
        onClose={() => setProblem(undefined)}
        className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl border border-line bg-surface p-6 text-ink backdrop:bg-ink/40 dark:backdrop:bg-page/80"
      >
        <form method="post" noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
          <h2 id={headingId} className="text-xl font-semibold tracking-tight">
            Delete your account?
          </h2>
          <p>Everything you have in HowSure is deleted. This can’t be undone.</p>
          <Field label="Type your email to confirm" problem={problem}>
            {(control) => <input {...control} name="confirm_email" type="email" autoComplete="off" />}
          </Field>
          <div className="flex flex-wrap justify-end gap-3">
            <Button busy={busy} onClick={() => !busy && dialog.current?.close()}>
              Cancel
            </Button>
            <Button type="submit" look="danger" busy={busy}>
              Delete my account
            </Button>
          </div>
        </form>
      </dialog>
    </>
  );
}
