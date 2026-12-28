import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";

export const metadata: Metadata = { title: "Tasks" };

export default function TasksPage() {
  return (
    <AppShell title="Tasks">
      <p className="text-muted">No Tasks yet.</p>
    </AppShell>
  );
}
