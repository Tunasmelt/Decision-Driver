"use client";

import { Trash2 } from "lucide-react";
import { useRef, useState, type SubmitEvent } from "react";
import { Button, Field, Problem } from "@/components/shell/form";
import { cn } from "@/lib/utils";
import {
  addCriterion,
  changeCriterion,
  deleteCriterion,
  oneToFive,
  suggestCriteria,
  type Criterion,
  type Decision,
  type SuggestedCriterion,
} from "../decisions";
import { AskAi, IconButton, landing, leaveEntry, Region } from "./parts";
import { useChoice, useSaving, type Save } from "./use-decision";

const weights = oneToFive.map((weight) => <option key={weight}>{weight}</option>);

export function Criteria({ decision, save }: { decision: Decision; save: Save }) {
  const { id, criteria } = decision;
  return (
    <Region title="Criteria">
      <p className="text-muted">What matters to you, and how much. Weight 5 counts the most.</p>
      {criteria.length > 0 && (
        <ul role="list" aria-label="Criteria" className="divide-y divide-line border-y border-line">
          {criteria.map((criterion) => (
            <CriterionItem key={criterion.id} decisionId={id} criterion={criterion} save={save} />
          ))}
        </ul>
      )}
      <NewCriterion decisionId={id} save={save} />
      <Suggestions decision={decision} save={save} />
    </Region>
  );
}

function CriterionItem({ decisionId, criterion, save }: { decisionId: string; criterion: Criterion; save: Save }) {
  const { id, name, weight } = criterion;
  const { busy, problem, run } = useSaving(save);
  const chosen = useChoice(`${weight}`, save, (value) =>
    changeCriterion(decisionId, id, { weight: Number(value) }),
  );
  const wrong = chosen.problem ?? problem;
  return (
    <li {...landing} aria-busy={busy || chosen.busy} className={cn(landing.className, "py-1.5")}>
      <div className={cn("flex items-start gap-2 transition-opacity", busy && "opacity-60")}>
        <span className="min-w-0 flex-1 py-2.5 wrap-anywhere">{name}</span>
        <label className="flex shrink-0 items-center gap-2 text-sm text-muted">
          Weight
          <select
            aria-label={`Weight of ${name}`}
            value={chosen.value}
            onChange={({ target }) => chosen.choose(target.value)}
            className="h-11 w-16 rounded-lg border border-field-line bg-surface px-3 text-base text-ink"
          >
            {weights}
          </select>
        </label>
        <div className="-mr-3">
          <IconButton
            aria-label={`Delete ${name}`}
            busy={busy}
            onClick={async ({ currentTarget }) => {
              const leave = leaveEntry(currentTarget);
              if (await run(() => deleteCriterion(decisionId, id))) leave();
            }}
          >
            <Trash2 aria-hidden className="size-4.5" />
          </IconButton>
        </div>
      </div>
      {wrong && (
        <div className="pb-2">
          <Problem>{wrong}</Problem>
        </div>
      )}
    </li>
  );
}

const fresh = { name: "", weight: "3" };

function NewCriterion({ decisionId, save }: { decisionId: string; save: Save }) {
  const [typed, setTyped] = useState(fresh);
  const { busy, problem, setProblem, run } = useSaving(save);
  const nameField = useRef<HTMLInputElement>(null);

  async function onSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    if (!typed.name.trim()) {
      setProblem("Enter a name for the Criterion.");
      nameField.current?.focus();
      return;
    }
    const added = await run(() => addCriterion(decisionId, { name: typed.name, weight: Number(typed.weight) }));
    // Keeps what was typed while the Criterion was being saved.
    if (added) setTyped((now) => (now === typed ? fresh : now));
  }

  return (
    <form
      method="post"
      noValidate
      onSubmit={onSubmit}
      className="grid grid-cols-[5rem_1fr] items-start gap-x-4 gap-y-3 sm:grid-cols-[1fr_5rem_auto]"
    >
      <div className="col-span-2 sm:col-span-1">
        <Field label="New Criterion" problem={problem}>
          {(props) => (
            <input
              {...props}
              ref={nameField}
              autoComplete="off"
              value={typed.name}
              onChange={({ target }) => {
                setTyped((now) => ({ ...now, name: target.value }));
                setProblem(undefined);
              }}
            />
          )}
        </Field>
      </div>
      <Field label="Weight">
        {(props) => (
          <select
            {...props}
            value={typed.weight}
            onChange={({ target }) => setTyped((now) => ({ ...now, weight: target.value }))}
          >
            {weights}
          </select>
        )}
      </Field>
      {/* The margin is the height of the label, so the button lines up with the fields. */}
      <Button type="submit" busy={busy} className="mt-6.5 justify-self-start">
        Add Criterion
      </Button>
    </form>
  );
}

const sameName = (one: { name: string }, other: { name: string }) =>
  one.name.trim().toLowerCase() === other.name.trim().toLowerCase();

/** Drafts. They live only here until they are accepted. */
function Suggestions({ decision, save }: { decision: Decision; save: Save }) {
  const [suggested, setSuggested] = useState<SuggestedCriterion[]>([]);
  // One may have been added by hand while AI was at work.
  const drafts = suggested.filter((draft) => !decision.criteria.some((criterion) => sameName(criterion, draft)));
  const drop = (gone: SuggestedCriterion) => setSuggested((now) => now.filter((draft) => draft !== gone));

  async function ask() {
    const { data, problem } = await suggestCriteria(decision.id);
    if (!data) return { problem };
    setSuggested(data.suggestions);
    return { done: "The suggestions are ready." };
  }

  return (
    <div className="flex flex-col gap-4">
      <AskAi label="Suggest Criteria" busyLabel="Suggesting Criteria…" ask={ask} />
      {drafts.length > 0 && (
        <ul role="list" aria-label="Suggested Criteria" className="divide-y divide-line border-y border-line">
          {drafts.map((draft) => (
            <Suggestion key={draft.name} decisionId={decision.id} draft={draft} save={save} drop={drop} />
          ))}
        </ul>
      )}
    </div>
  );
}

function Suggestion({
  decisionId,
  draft,
  save,
  drop,
}: {
  decisionId: string;
  draft: SuggestedCriterion;
  save: Save;
  drop: (draft: SuggestedCriterion) => void;
}) {
  const { name, reason } = draft;
  const { busy, problem, run } = useSaving(save);
  return (
    <li {...landing} aria-busy={busy} className={cn(landing.className, "flex flex-col gap-3 py-4")}>
      <div className="wrap-anywhere">
        <p className="font-medium">{name}</p>
        <p className="text-sm text-muted">{reason}</p>
      </div>
      <div className="flex flex-wrap gap-3">
        <Button
          aria-label={`Accept ${name}`}
          busy={busy}
          onClick={async ({ currentTarget }) => {
            const leave = leaveEntry(currentTarget);
            if (!(await run(() => addCriterion(decisionId, { name })))) return;
            leave();
            drop(draft);
          }}
        >
          Accept
        </Button>
        <Button
          aria-label={`Dismiss ${name}`}
          busy={busy}
          onClick={({ currentTarget }) => {
            if (busy) return;
            leaveEntry(currentTarget)();
            drop(draft);
          }}
        >
          Dismiss
        </Button>
      </div>
      {problem && <Problem>{problem}</Problem>}
    </li>
  );
}
