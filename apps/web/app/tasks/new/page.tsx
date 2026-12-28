import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { TaskForm } from "../task-form";

export const metadata: Metadata = { title: "New Task" };

export default function NewTaskPage() {
  return (
    <AppShell title="New Task">
      <TaskForm />
    </AppShell>
  );
}
