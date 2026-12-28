import { useId, type ComponentProps, type ReactNode } from "react";
import { cn } from "@/lib/utils";

const looks = {
  primary: "bg-accent text-on-accent hover:opacity-90",
  quiet: "border border-field-line bg-surface text-ink hover:bg-page",
  danger: "bg-danger text-on-danger hover:opacity-90",
};

/** `busy` marks a button whose work is under way. It keeps the focus, so handlers must ignore a second press. */
export function Button({
  look = "quiet",
  busy = false,
  className,
  ...props
}: ComponentProps<"button"> & { look?: keyof typeof looks; busy?: boolean }) {
  return (
    <button
      type="button"
      aria-disabled={busy}
      className={cn(
        "inline-flex min-h-11 cursor-pointer items-center justify-center rounded-lg px-4 font-medium transition-opacity",
        "aria-disabled:cursor-default aria-disabled:opacity-60",
        looks[look],
        className,
      )}
      {...props}
    />
  );
}

export function Problem({ id, children }: { id?: string; children: ReactNode }) {
  return (
    <p id={id} role="alert" className="text-sm text-danger">
      {children}
    </p>
  );
}

export type ControlProps = {
  id: string;
  className: string;
  "aria-describedby"?: string;
  "aria-invalid"?: true;
};

/** A label, its control, and what is wrong with it. `children` puts the given props on the control. */
export function Field({
  label,
  hint,
  problem,
  children,
}: {
  label: string;
  hint?: string;
  problem?: string;
  children: (control: ControlProps) => ReactNode;
}) {
  const id = useId();
  const describedBy = [hint && `${id}-hint`, problem && `${id}-problem`].filter(Boolean).join(" ");
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children({
        id,
        className:
          "h-11 w-full min-w-0 rounded-lg border border-field-line bg-surface px-3 text-base text-ink aria-[invalid=true]:border-danger",
        "aria-describedby": describedBy || undefined,
        "aria-invalid": problem ? true : undefined,
      })}
      {hint && (
        <p id={`${id}-hint`} className="text-sm text-muted">
          {hint}
        </p>
      )}
      {problem && <Problem id={`${id}-problem`}>{problem}</Problem>}
    </div>
  );
}
