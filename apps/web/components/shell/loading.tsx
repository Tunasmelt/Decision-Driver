import { Button, Problem } from "./form";

/** Stands in for content that is still loading, or that could not be loaded. */
export function Loading({ problem, retry }: { problem?: string; retry: () => void }) {
  if (!problem)
    return (
      <p role="status" className="text-muted">
        Loading…
      </p>
    );
  return (
    <div className="flex flex-col items-start gap-3">
      <Problem>{problem}</Problem>
      <Button onClick={retry}>Try again</Button>
    </div>
  );
}
