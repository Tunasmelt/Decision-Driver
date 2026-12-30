"use client";

import { Pencil, Trash2 } from "lucide-react";
import { useRef, useState, type SubmitEvent } from "react";
import { Button, Field, Problem } from "@/components/shell/form";
import { cn } from "@/lib/utils";
import {
  capitalised,
  changeAnalysisItem,
  deleteAnalysisItem,
  levels,
  type AnalysisItem,
  type Decision,
} from "../decisions";
import { AskAi, IconButton, landing, leaveEntry, Region } from "./parts";
import { useSaving, type Save } from "./use-decision";

const sections: Record<AnalysisItem["section"], string> = {
  pro: "Pros",
  con: "Cons",
  risk: "Risks",
  short_term: "Short-term impact",
  long_term: "Long-term impact",
  cost_benefit: "Cost and benefit",
  question: "Unanswered questions",
};
const sectionKeys = Object.keys(sections) as AnalysisItem["section"][];

type Editing = { optionId: string; item: AnalysisItem };

export function Analysis({
  decision,
  save,
  analyse,
}: {
  decision: Decision;
  save: Save;
  analyse: () => Promise<string | undefined>;
}) {
  const { options } = decision;
  // A new analysis replaces items. One that is being edited stays, so that what was typed is not lost.
  const [editing, setEditing] = useState<Editing[]>([]);

  async function ask() {
    const problem = await analyse();
    return problem ? { problem } : { done: "The analysis is ready." };
  }

  const parts = options.map((option) => ({
    option,
    replaced: editing
      .filter(({ optionId, item }) => optionId === option.id && !option.analysis.some(({ id }) => id === item.id))
      .map(({ item }) => item),
  }));

  return (
    <Region title="Analysis">
      <p className="text-muted">
        AI writes pros, cons, risks and more for each Option, and proposes scores. What you edit and the scores you
        fill in stay when you analyse again. Empty scores are filled in.
      </p>
      <AskAi label="Analyse Options" busyLabel="Analysing Options…" ask={ask} />
      {parts.some(({ option, replaced }) => option.analysis.length + replaced.length > 0) &&
        parts.map(({ option, replaced }) => (
          <section key={option.id} className="flex flex-col gap-4 pt-4">
            <h3 {...landing} className={cn(landing.className, "text-lg font-semibold wrap-anywhere")}>
              {option.name}
            </h3>
            {option.analysis.length + replaced.length === 0 && (
              <p className="text-muted">No analysis of this Option.</p>
            )}
            {sectionKeys.map((section) => {
              const items = [...option.analysis, ...replaced].filter((item) => item.section === section);
              return (
                items.length > 0 && (
                  <div key={section}>
                    <h4 className="text-sm font-medium text-muted">{sections[section]}</h4>
                    <ul role="list">
                      {items.map((item) => (
                        <Item
                          key={item.id}
                          decisionId={decision.id}
                          item={item}
                          replaced={replaced.includes(item)}
                          editing={editing.some((edited) => edited.item.id === item.id)}
                          setEditing={(on) =>
                            setEditing((now) => [
                              ...now.filter((edited) => edited.item.id !== item.id),
                              ...(on ? [{ optionId: option.id, item }] : []),
                            ])
                          }
                          save={save}
                        />
                      ))}
                    </ul>
                  </div>
                )
              );
            })}
          </section>
        ))}
    </Region>
  );
}

function Item({
  decisionId,
  item,
  replaced,
  editing,
  setEditing,
  save,
}: {
  decisionId: string;
  item: AnalysisItem;
  replaced: boolean;
  editing: boolean;
  setEditing: (on: boolean) => void;
  save: Save;
}) {
  const { id, text, likelihood, impact } = item;
  const { busy, problem, run } = useSaving(save);
  const entry = useRef<HTMLLIElement>(null);

  function close() {
    const li = entry.current;
    // The form goes away. The focus stays with its item, unless it has moved on already.
    if (li?.contains(document.activeElement)) {
      if (replaced) leaveEntry(li)();
      else li.focus();
    }
    setEditing(false);
  }

  return (
    <li ref={entry} {...landing} aria-busy={busy} className={landing.className}>
      {editing ? (
        <ItemForm decisionId={decisionId} item={item} replaced={replaced} save={save} onClose={close} />
      ) : (
        <div className={cn("flex items-start transition-opacity", busy && "opacity-60")}>
          <div className="min-w-0 flex-1 py-2.5 wrap-anywhere">
            <p className="whitespace-pre-line">{text}</p>
            {likelihood && impact && (
              <p className="text-sm text-muted">
                Likelihood {likelihood} · Impact {impact}
              </p>
            )}
          </div>
          <div className="-mr-3 flex shrink-0">
            <IconButton aria-label={`Edit ${text}`} busy={busy} onClick={() => !busy && setEditing(true)}>
              <Pencil aria-hidden className="size-4.5" />
            </IconButton>
            <IconButton
              aria-label={`Delete ${text}`}
              busy={busy}
              onClick={async ({ currentTarget }) => {
                const leave = leaveEntry(currentTarget);
                if (await run(() => deleteAnalysisItem(decisionId, id))) leave();
              }}
            >
              <Trash2 aria-hidden className="size-4.5" />
            </IconButton>
          </div>
        </div>
      )}
      {problem && (
        <div className="pb-2">
          <Problem>{problem}</Problem>
        </div>
      )}
    </li>
  );
}

function ItemForm({
  decisionId,
  item,
  replaced,
  save,
  onClose,
}: {
  decisionId: string;
  item: AnalysisItem;
  replaced: boolean;
  save: Save;
  onClose: () => void;
}) {
  const [typed, setTyped] = useState({ text: item.text, likelihood: item.likelihood, impact: item.impact });
  const [textless, setTextless] = useState(false);
  const { busy, problem, setProblem, run } = useSaving(save);
  const textField = useRef<HTMLTextAreaElement>(null);

  function change(changes: Partial<typeof typed>) {
    setTyped((now) => ({ ...now, ...changes }));
    setTextless(false);
    setProblem(undefined);
  }

  async function onSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || replaced) return;
    if (!typed.text.trim()) {
      setTextless(true);
      textField.current?.focus();
      return;
    }
    // Only what differs from the saved item.
    const changes = Object.fromEntries(
      Object.entries(typed).filter(([field, value]) => value !== item[field as keyof typeof typed]),
    );
    if (await run(() => changeAnalysisItem(decisionId, item.id, changes))) onClose();
  }

  return (
    <form
      method="post"
      noValidate
      aria-label={`Edit ${item.text}`}
      onSubmit={onSubmit}
      className="flex flex-col gap-4 py-2.5"
    >
      <Field label="Text" problem={textless ? "Enter a text for the item." : undefined}>
        {(props) => (
          <textarea
            {...props}
            ref={textField}
            autoFocus
            rows={3}
            value={typed.text}
            onChange={({ target }) => change({ text: target.value })}
            className={cn(props.className, "h-auto py-2.5")}
          />
        )}
      </Field>
      {item.section === "risk" && (
        <div className="grid grid-cols-2 gap-4">
          {(["likelihood", "impact"] as const).map((field) => (
            <Field key={field} label={capitalised(field)}>
              {(props) => (
                <select
                  {...props}
                  value={typed[field] ?? ""}
                  onChange={({ target }) => change({ [field]: target.value })}
                >
                  {levels.map((level) => (
                    <option key={level} value={level}>
                      {capitalised(level)}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          ))}
        </div>
      )}
      {problem && !replaced && <Problem>{problem}</Problem>}
      {replaced && (
        <Problem>A new analysis replaced this item, so it can’t be saved. Copy your text if you want to keep it.</Problem>
      )}
      <div className="flex flex-wrap gap-3">
        {!replaced && (
          <Button type="submit" busy={busy}>
            Save
          </Button>
        )}
        <Button onClick={onClose}>{replaced ? "Close" : "Cancel"}</Button>
      </div>
    </form>
  );
}
