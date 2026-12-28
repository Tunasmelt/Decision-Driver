import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";

export const metadata: Metadata = { title: "Today" };

export default function TodayPage() {
  return (
    <AppShell title="Today">
      <p className="text-muted">Nothing planned yet.</p>
    </AppShell>
  );
}
