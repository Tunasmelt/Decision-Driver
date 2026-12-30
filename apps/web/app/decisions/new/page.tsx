import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { DecisionForm } from "../decision-form";

export const metadata: Metadata = { title: "New Decision" };

export default function NewDecisionPage() {
  return (
    <AppShell title="New Decision">
      <DecisionForm />
    </AppShell>
  );
}
