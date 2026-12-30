import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { EditDecision } from "./edit-decision";

export const metadata: Metadata = { title: "Edit Decision" };

export default async function EditDecisionPage({ params }: PageProps<"/decisions/[id]/edit">) {
  const { id } = await params;
  return (
    <AppShell title="Edit Decision">
      <EditDecision key={id} id={id} />
    </AppShell>
  );
}
