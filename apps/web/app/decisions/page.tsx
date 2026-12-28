import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";

export const metadata: Metadata = { title: "Decisions" };

export default function DecisionsPage() {
  return (
    <AppShell title="Decisions">
      <p className="text-muted">No Decisions yet.</p>
    </AppShell>
  );
}
