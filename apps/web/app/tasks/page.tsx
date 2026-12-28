import type { Metadata } from "next";
import Link from "next/link";
import { AppShell } from "@/components/shell/app-shell";
import { primaryLink } from "./look";
import { TaskList } from "./task-list";
import { shows, type Show } from "./tasks";

export const metadata: Metadata = { title: "Tasks" };

export default async function TasksPage({ searchParams }: PageProps<"/tasks">) {
  const wanted = (await searchParams).show;
  const show: Show = wanted === "done" || wanted === "dropped" ? wanted : "open";
  return (
    <AppShell title="Tasks">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <ul role="list" aria-label="Show" className="-ml-3 flex">
          {(Object.keys(shows) as Show[]).map((key) => (
            <li key={key}>
              <Link
                href={key === "open" ? "/tasks" : `/tasks?show=${key}`}
                aria-current={key === show ? "page" : undefined}
                className="flex min-h-11 items-center px-3 text-muted underline-offset-8 hover:text-ink aria-[current=page]:font-semibold aria-[current=page]:text-accent aria-[current=page]:underline aria-[current=page]:decoration-2"
              >
                {shows[key]}
              </Link>
            </li>
          ))}
        </ul>
        <Link href="/tasks/new" className={primaryLink}>
          New Task
        </Link>
      </div>
      <TaskList key={show} show={show} />
    </AppShell>
  );
}
