import { useId, useState, type ComponentProps, type ReactNode } from "react";
import { Button, Problem } from "@/components/shell/form";
import { cn } from "@/lib/utils";

/** For what can get the focus from `leaveEntry`. The margin keeps it clear of the bar at the bottom of a phone. */
export const landing = { tabIndex: -1, className: "scroll-mb-24" };

export function Region({ title, aside, children }: { title: string; aside?: string; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="flex flex-col gap-4 border-t border-line pt-6">
      <div className="flex items-baseline justify-between gap-4">
        <h2 id={id} {...landing} className={cn(landing.className, "text-xl font-semibold tracking-tight")}>
          {title}
        </h2>
        {aside && <p className="text-muted tabular-nums">{aside}</p>}
      </div>
      {children}
    </section>
  );
}

/** A button that is only an icon, so it needs an `aria-label`. */
export const IconButton = ({ busy = false, ...props }: ComponentProps<"button"> & { busy?: boolean }) => (
  <button
    type="button"
    aria-disabled={busy}
    className="flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-lg text-muted transition-opacity hover:text-ink aria-disabled:cursor-default aria-disabled:opacity-60"
    {...props}
  />
);

/**
 * Call it when a control in a list entry is pressed. Call what it returns once the entry goes away: it moves the
 * focus to the next entry, or else the one before, or else the heading above. It leaves a focus elsewhere alone.
 */
export function leaveEntry(pressed: HTMLElement) {
  const entry = pressed.closest("li")!;
  const after: (Element | null)[] = [];
  for (let next = entry.nextElementSibling; next; next = next.nextElementSibling) after.push(next);
  for (let next = entry.previousElementSibling; next; next = next.previousElementSibling) after.push(next);
  for (let part = entry.closest("section"); part; part = part.parentElement?.closest("section") ?? null)
    after.push(part.querySelector("h2, h3"));
  return () => {
    const { activeElement } = document;
    if (activeElement !== document.body && !entry.contains(activeElement)) return;
    (after.find((element) => element?.isConnected) as HTMLElement | undefined)?.focus();
  };
}

/** A button that asks AI. `ask` gives what went wrong, or what to say when it is done. */
export function AskAi({
  label,
  busyLabel,
  ask,
}: {
  label: string;
  busyLabel: string;
  ask: () => Promise<{ problem: string } | { done: string }>;
}) {
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<{ problem?: string; done?: string }>({});

  async function onClick() {
    if (busy) return;
    setBusy(true);
    setOutcome({});
    setOutcome(await ask());
    setBusy(false);
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button busy={busy} onClick={onClick}>
          {busy ? busyLabel : label}
        </Button>
        <p role="status" className="text-sm text-muted">
          {busy ? "AI is at work. This can take a minute, and you can go on here." : outcome.done}
        </p>
      </div>
      {outcome.problem && <Problem>{outcome.problem}</Problem>}
    </div>
  );
}
