import type { Metadata } from "next";
import Link from "next/link";
import { AppShell } from "@/components/shell/app-shell";
import { primaryLink } from "../tasks/look";
import { DecisionList } from "./decision-list";

export const metadata: Metadata = { title: "Decisions" };

export default function DecisionsPage() {
  return (
    <AppShell title="Decisions">
      <div className="mb-6 flex">
        <Link href="/decisions/new" className={primaryLink}>
          New Decision
        </Link>
      </div>
      <DecisionList />
    </AppShell>
  );
}
