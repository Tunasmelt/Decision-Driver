import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";

export const metadata: Metadata = { title: "Ledger" };

export default function LedgerPage() {
  return (
    <AppShell title="Ledger">
      <p className="text-muted">No past Decisions yet.</p>
    </AppShell>
  );
}
