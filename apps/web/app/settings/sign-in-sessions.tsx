"use client";

import { useState } from "react";
import { answerOf, api } from "@/components/shell/api";
import { signOut } from "@/components/shell/auth/auth";
import { deviceName } from "@/components/shell/device-name";
import { Button, Problem } from "@/components/shell/form";
import { Loading } from "@/components/shell/loading";
import { openPage } from "@/components/shell/open-page";
import { useProfile } from "@/components/shell/profile";
import { showTime } from "@/components/shell/time";
import { useAnswer } from "@/components/shell/use-answer";

const loadSessions = () => answerOf(api.GET("/v1/sign-in-sessions"));

export function SignInSessions() {
  const profile = useProfile();
  const { answer, retry } = useAnswer(loadSessions);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();

  async function leave(everywhere: boolean) {
    if (busy) return;
    setBusy(true);
    setProblem(undefined);
    if (everywhere) {
      const ended = await answerOf(api.DELETE("/v1/sign-in-sessions"));
      if (ended.problem) {
        setProblem(ended.problem);
        setBusy(false);
        return;
      }
    }
    // After signing out everywhere this only clears the cookies, so a failure no longer matters.
    const refused = await signOut();
    if (refused && !everywhere) {
      setProblem(refused.form);
      setBusy(false);
      return;
    }
    openPage("/auth/sign-in");
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Waits for the profile too, so that times never appear in one zone and jump to another. */}
      {answer?.data && profile.answer ? (
        <ul role="list" aria-label="Sign-in Sessions" className="divide-y divide-line border-y border-line">
          {answer.data.map(({ id, device, signed_in_at, current }) => (
            <li key={id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-3">
              <span className="min-w-0 wrap-anywhere">
                <span className="font-medium">{deviceName(device)}</span>
                {current && <span className="text-muted"> · This device</span>}
              </span>
              <time dateTime={signed_in_at} className="text-sm text-muted tabular-nums">
                {showTime(signed_in_at, profile.timeZone)}
              </time>
            </li>
          ))}
        </ul>
      ) : (
        <Loading problem={answer?.problem} retry={retry} />
      )}
      {problem && <Problem>{problem}</Problem>}
      <div className="flex flex-wrap gap-3">
        <Button busy={busy} onClick={() => leave(false)}>
          Sign out
        </Button>
        <Button busy={busy} onClick={() => leave(true)}>
          Sign out everywhere
        </Button>
      </div>
    </div>
  );
}
