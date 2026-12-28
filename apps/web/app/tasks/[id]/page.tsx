import type { Metadata } from "next";
import { TaskPage } from "./task-page";

export const metadata: Metadata = { title: "Task" };

export default async function Page({ params }: PageProps<"/tasks/[id]">) {
  const { id } = await params;
  return <TaskPage key={id} id={id} />;
}
