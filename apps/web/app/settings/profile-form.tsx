"use client";

import { useState, type SubmitEvent } from "react";
import { answerOf, api, type Profile } from "@/components/shell/api";
import { Button, Field, Problem } from "@/components/shell/form";
import { Loading } from "@/components/shell/loading";
import { useProfile } from "@/components/shell/profile";
import { timeZones } from "@/components/shell/time";

const weekdays = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"] as const;

type Outcome = { saved?: true; name?: string; hours?: string; form?: string };

function check({ name, work_start, work_end }: { name: string; work_start: string; work_end: string }): Outcome {
  const problems: Outcome = {};
  if (!name) problems.name = "Enter a name to show in HowSure.";
  if (!work_start || !work_end) problems.hours = "Enter when your work starts and ends.";
  else if (work_end <= work_start) problems.hours = "Working hours must end after they start.";
  return problems;
}

export function ProfileForm() {
  const { answer, timeZone, setProfile, retry } = useProfile();
  return (
    // Keeps the height of the form, so that nothing below it moves when it appears.
    <div className="min-h-96 sm:min-h-76">
      {answer?.data ? (
        <LoadedForm profile={answer.data} timeZone={timeZone} onSaved={setProfile} />
      ) : (
        <Loading problem={answer?.problem} retry={retry} />
      )}
    </div>
  );
}

function LoadedForm({
  profile,
  timeZone,
  onSaved,
}: {
  profile: Profile;
  timeZone: string;
  onSaved: (profile: Profile) => void;
}) {
  const [outcome, setOutcome] = useState<Outcome>({});
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const typed = new FormData(event.currentTarget);
    const text = (field: string) => String(typed.get(field) ?? "").trim();
    const changes = {
      name: text("name"),
      time_zone: text("time_zone"),
      week_start_day: weekdays.find((day) => day === text("week_start_day")),
      work_start: text("work_start"),
      work_end: text("work_end"),
    };
    const problems = check(changes);
    setOutcome(problems);
    if (Object.keys(problems).length > 0) return;
    setBusy(true);
    const { data, problem } = await answerOf(api.PATCH("/v1/profile", { body: changes }));
    setBusy(false);
    if (data) onSaved(data);
    setOutcome(data ? { saved: true } : { form: problem });
  }

  return (
    <form method="post" noValidate onSubmit={onSubmit} onChange={() => setOutcome({})} className="flex flex-col gap-4">
      <Field label="Name" problem={outcome.name}>
        {(control) => <input {...control} name="name" autoComplete="name" defaultValue={profile.name} />}
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Time zone">
          {(control) => (
            <select {...control} name="time_zone" defaultValue={timeZone}>
              {timeZones(timeZone).map((zone) => (
                <option key={zone} value={zone}>
                  {zone.replaceAll("_", " ")}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Week starts on">
          {(control) => (
            <select {...control} name="week_start_day" defaultValue={profile.week_start_day}>
              {weekdays.map((day) => (
                <option key={day} value={day}>
                  {day[0].toUpperCase() + day.slice(1)}
                </option>
              ))}
            </select>
          )}
        </Field>
      </div>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Work starts">
          {(control) => (
            <input
              {...control}
              name="work_start"
              type="time"
              defaultValue={profile.work_start}
              aria-describedby={outcome.hours && "hours-problem"}
              aria-invalid={outcome.hours ? true : undefined}
            />
          )}
        </Field>
        <Field label="Work ends">
          {(control) => (
            <input
              {...control}
              name="work_end"
              type="time"
              defaultValue={profile.work_end}
              aria-describedby={outcome.hours && "hours-problem"}
              aria-invalid={outcome.hours ? true : undefined}
            />
          )}
        </Field>
      </div>
      {outcome.hours && <Problem id="hours-problem">{outcome.hours}</Problem>}
      {outcome.form && <Problem>{outcome.form}</Problem>}
      <div className="flex items-center gap-4">
        <Button type="submit" look="primary" busy={busy}>
          Save
        </Button>
        <p role="status" className="text-muted">
          {outcome.saved && "Saved"}
        </p>
      </div>
    </form>
  );
}
