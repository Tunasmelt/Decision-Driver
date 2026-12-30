"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type SubmitEvent } from "react";
import { Button, Field, Problem } from "@/components/shell/form";
import { cn } from "@/lib/utils";
import { quietLink } from "../tasks/look";
import {
  addDecision,
  capitalised,
  categories,
  changeDecision,
  levels,
  reversibilities,
  type Decision,
} from "./decisions";

const fields = ["title", "objective", "deadline", "category", "importance", "reversibility"] as const;
type Values = Record<(typeof fields)[number], string | null>;
type Problems = Partial<Record<"title" | "objective" | "deadline" | "form", string>>;

const choices = [
  { name: "category", label: "Category", values: categories },
  { name: "importance", label: "Importance", values: levels },
  { name: "reversibility", label: "Reversibility", values: reversibilities },
] as const;

const control = (form: HTMLFormElement, name: string) => form.elements.namedItem(name) as HTMLInputElement;

/** What was typed, or what is wrong with it. */
function read(form: HTMLFormElement): { values: Values; problems: Problems } {
  const values = Object.fromEntries(
    fields.map((name) => [name, control(form, name).value.trim() || null]),
  ) as Values;
  const problems: Problems = {};
  if (!values.title) problems.title = "Enter a title for the Decision.";
  if (!values.objective) problems.objective = "Enter an objective for the Decision.";
  // A date that is only half filled in reads as empty, so it would be dropped without a word.
  if (control(form, "deadline").validity.badInput) problems.deadline = "Finish the deadline, or clear it.";
  return { values, problems };
}

/** Only what differs from the saved Decision, so that saving never undoes a change made somewhere else. */
const changesTo = (decision: Decision, values: Values) =>
  Object.fromEntries(fields.filter((name) => values[name] !== decision[name]).map((name) => [name, values[name]]));

/** Creates a Decision, or edits the given one. */
export function DecisionForm({ decision }: { decision?: Decision }) {
  const router = useRouter();
  const [problems, setProblems] = useState<Problems>({});
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const { values, problems: found } = read(form);
    setProblems(found);
    const [first] = Object.keys(found);
    if (first) return control(form, first).focus();
    setBusy(true);
    const saved = decision
      ? await changeDecision(decision.id, changesTo(decision, values))
      : await addDecision(values);
    // Stays busy after saving: the next page is on its way, and a second press would save a second Decision.
    if (saved.data) return router.replace(`/decisions/${saved.data.id}`);
    setBusy(false);
    setProblems({ form: saved.problem });
  }

  return (
    <form method="post" noValidate onSubmit={onSubmit} onChange={() => setProblems({})} className="flex flex-col gap-5">
      <Field label="Title" problem={problems.title}>
        {(props) => <input {...props} name="title" autoComplete="off" defaultValue={decision?.title} />}
      </Field>
      <Field label="Objective" hint="What do you want to achieve?" problem={problems.objective}>
        {(props) => (
          <textarea
            {...props}
            name="objective"
            rows={4}
            defaultValue={decision?.objective}
            className={cn(props.className, "h-auto py-2.5")}
          />
        )}
      </Field>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Deadline" problem={problems.deadline}>
          {(props) => <input {...props} name="deadline" type="date" defaultValue={decision?.deadline ?? ""} />}
        </Field>
        {choices.map(({ name, label, values }) => (
          <Field key={name} label={label}>
            {(props) => (
              <select {...props} name={name} defaultValue={decision?.[name] ?? ""}>
                <option value="">Not set</option>
                {values.map((value) => (
                  <option key={value} value={value}>
                    {capitalised(value)}
                  </option>
                ))}
              </select>
            )}
          </Field>
        ))}
      </div>
      {problems.form && <Problem>{problems.form}</Problem>}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" look="primary" busy={busy}>
          Save
        </Button>
        <Link href={decision ? `/decisions/${decision.id}` : "/decisions"} className={quietLink}>
          Cancel
        </Link>
      </div>
    </form>
  );
}
