"use client";

import { Pencil, Trash2 } from "lucide-react";
import { useId, useRef, useState, type SubmitEvent } from "react";
import type { Answer } from "@/components/shell/api";
import { Button, Field, Problem } from "@/components/shell/form";
import { cn } from "@/lib/utils";
import { checkbox } from "../../tasks/look";
import { addOption, changeDecision, changeOption, deleteOption, type Decision, type Option } from "../decisions";
import { IconButton, landing, leaveEntry, Region } from "./parts";
import { useSaving, type Save } from "./use-decision";

type Values = Record<"name" | "description" | "rough_cost" | "rough_time", string>;
const empty: Values = { name: "", description: "", rough_cost: "", rough_time: "" };

export function Options({ decision, save }: { decision: Decision; save: Save }) {
  const { id, options } = decision;
  return (
    <Region title="Options" aside={`${options.length} of 6`}>
      {options.length > 0 && (
        <ul role="list" aria-label="Options" className="divide-y divide-line border-y border-line">
          {options.map((option) => (
            <OptionItem key={option.id} decisionId={id} option={option} save={save} />
          ))}
        </ul>
      )}
      <WaitOption decision={decision} save={save} />
      <OptionForm label="New Option" button="Add Option" save={save} send={(values) => addOption(id, values)} />
    </Region>
  );
}

function OptionItem({ decisionId, option, save }: { decisionId: string; option: Option; save: Save }) {
  const { id, name, description, rough_cost, rough_time, is_wait } = option;
  const { busy, problem, run } = useSaving(save);
  const [editing, setEditing] = useState(false);
  const entry = useRef<HTMLLIElement>(null);

  function close() {
    // The form goes away. The focus stays with its Option, unless it has moved on already.
    if (entry.current?.contains(document.activeElement)) entry.current.focus();
    setEditing(false);
  }

  return (
    <li ref={entry} {...landing} aria-busy={busy} className={cn(landing.className, "py-1.5")}>
      {editing ? (
        <div className="py-2.5">
          <OptionForm
            label={`Edit ${name}`}
            button="Save"
            saved={option}
            save={save}
            send={(values) => changeOption(decisionId, id, changesTo(option, values))}
            onClose={close}
          />
        </div>
      ) : (
        <div className={cn("flex items-start transition-opacity", busy && "opacity-60")}>
          <div className="min-w-0 flex-1 py-2.5 wrap-anywhere">
            <p className="font-medium">{name}</p>
            {description && <p className="mt-1 whitespace-pre-line">{description}</p>}
            {(rough_cost || rough_time) && (
              <p className="mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-sm text-muted">
                {rough_cost && <span className="min-w-0">Cost: {rough_cost}</span>}
                {rough_time && <span className="min-w-0">Time: {rough_time}</span>}
              </p>
            )}
          </div>
          <div className="-mr-3 flex shrink-0">
            <IconButton aria-label={`Edit ${name}`} busy={busy} onClick={() => !busy && setEditing(true)}>
              <Pencil aria-hidden className="size-4.5" />
            </IconButton>
            {!is_wait && (
              <IconButton
                aria-label={`Delete ${name}`}
                busy={busy}
                onClick={async ({ currentTarget }) => {
                  const leave = leaveEntry(currentTarget);
                  if (await run(() => deleteOption(decisionId, id))) leave();
                }}
              >
                <Trash2 aria-hidden className="size-4.5" />
              </IconButton>
            )}
          </div>
        </div>
      )}
      {problem && (
        <div className="pb-2.5">
          <Problem>{problem}</Problem>
        </div>
      )}
    </li>
  );
}

/** Only what differs from the saved Option. */
const changesTo = (option: Option, values: Values) =>
  Object.fromEntries(
    Object.entries(values).filter(([field, value]) => value.trim() !== (option[field as keyof Values] ?? "")),
  );

/** Adds an Option, or edits the `saved` one. */
function OptionForm({
  label,
  button,
  saved,
  save,
  send,
  onClose,
}: {
  label: string;
  button: string;
  saved?: Option;
  save: Save;
  send: (values: Values) => Promise<Answer<Decision>>;
  onClose?: () => void;
}) {
  const [typed, setTyped] = useState<Values>({
    name: saved?.name ?? "",
    description: saved?.description ?? "",
    rough_cost: saved?.rough_cost ?? "",
    rough_time: saved?.rough_time ?? "",
  });
  const [nameless, setNameless] = useState(false);
  const { busy, problem, setProblem, run } = useSaving(save);
  const nameField = useRef<HTMLInputElement>(null);

  const put = (field: keyof Values) => ({
    value: typed[field],
    onChange: ({ target }: { target: HTMLInputElement | HTMLTextAreaElement }) => {
      setTyped((now) => ({ ...now, [field]: target.value }));
      setNameless(false);
      setProblem(undefined);
    },
  });

  async function onSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    if (!typed.name.trim()) {
      setNameless(true);
      nameField.current?.focus();
      return;
    }
    if (!(await run(() => send(typed)))) return;
    if (onClose) onClose();
    // Keeps what was typed while the Option was being saved.
    else setTyped((now) => (now === typed ? empty : now));
  }

  return (
    <form method="post" noValidate aria-label={label} onSubmit={onSubmit} className="flex flex-col gap-4">
      <Field label="Option name" problem={nameless ? "Enter a name for the Option." : undefined}>
        {(props) => <input {...props} {...put("name")} ref={nameField} autoComplete="off" autoFocus={!!saved} />}
      </Field>
      <Field label="Description">
        {(props) => (
          <textarea {...props} {...put("description")} rows={2} className={cn(props.className, "h-auto py-2.5")} />
        )}
      </Field>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Rough cost">
          {(props) => <input {...props} {...put("rough_cost")} autoComplete="off" />}
        </Field>
        <Field label="Rough time">
          {(props) => <input {...props} {...put("rough_time")} autoComplete="off" />}
        </Field>
      </div>
      {problem && <Problem>{problem}</Problem>}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" busy={busy}>
          {button}
        </Button>
        {onClose && <Button onClick={onClose}>Cancel</Button>}
      </div>
    </form>
  );
}

function WaitOption({ decision, save }: { decision: Decision; save: Save }) {
  const { busy, problem, run } = useSaving(save);
  const hintId = useId();
  return (
    <div className="flex flex-col gap-1">
      <div className={cn("flex min-h-11 items-center transition-opacity", busy && "opacity-60")}>
        <label className="-ml-3 flex cursor-pointer items-center">
          <span className="flex size-11 shrink-0 items-center justify-center">
            {/* Shows what is saved, so it only changes once the API has answered. */}
            <input
              type="checkbox"
              aria-disabled={busy}
              aria-describedby={hintId}
              checked={decision.wait_option}
              onChange={() => run(() => changeDecision(decision.id, { wait_option: !decision.wait_option }))}
              className={checkbox}
            />
          </span>
          Do nothing / wait
        </label>
      </div>
      <p id={hintId} className="text-sm text-muted">
        Counts as one of the 2 to 6 Options while it is on.
      </p>
      {problem && <Problem>{problem}</Problem>}
    </div>
  );
}
