import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { EditTask } from "./edit-task";

export const metadata: Metadata = { title: "Edit Task" };

export default async function EditTaskPage({ params }: PageProps<"/tasks/[id]/edit">) {
  const { id } = await params;
  return (
    <AppShell title="Edit Task">
      <EditTask key={id} id={id} />
    </AppShell>
  );
}
