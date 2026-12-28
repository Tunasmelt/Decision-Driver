"use client";

import { BookOpen, ListChecks, Settings, Split, Sun } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { Brand } from "./brand";

const targets = [
  { href: "/today", label: "Today", Icon: Sun },
  { href: "/tasks", label: "Tasks", Icon: ListChecks },
  { href: "/decisions", label: "Decisions", Icon: Split },
  { href: "/ledger", label: "Ledger", Icon: BookOpen },
  { href: "/settings", label: "Settings", Icon: Settings },
] as const;

/** One navigation for every screen: a bar at the bottom of a phone, a bar at the side of a wide screen. */
export function Navigation() {
  const pathname = usePathname();
  return (
    <nav
      aria-label="Main"
      className={cn(
        "fixed inset-x-0 bottom-0 z-10 border-t border-line bg-surface pb-[env(safe-area-inset-bottom)]",
        "md:sticky md:inset-x-auto md:top-0 md:h-dvh md:w-60 md:shrink-0 md:border-t-0 md:border-r md:px-3 md:py-6",
      )}
    >
      <div className="mb-6 hidden px-3 md:block">
        <Brand />
      </div>
      <ul role="list" className="grid grid-cols-5 md:flex md:flex-col md:gap-1">
        {targets.map(({ href, label, Icon }) => (
          <li key={href}>
            <Link
              href={href}
              aria-current={pathname === href ? "page" : undefined}
              className={cn(
                "flex min-h-14 flex-col items-center justify-center gap-1 text-xs text-muted -outline-offset-2 hover:text-ink",
                "aria-[current=page]:font-semibold aria-[current=page]:text-accent",
                "md:min-h-11 md:flex-row md:justify-start md:gap-3 md:rounded-lg md:px-3 md:text-base md:aria-[current=page]:bg-page",
              )}
            >
              <Icon aria-hidden className="size-5" />
              {label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
