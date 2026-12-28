import type { ReactNode } from "react";
import { Navigation } from "./navigation";
import { ProfileProvider } from "./profile";

/** What every signed-in page has around it: the navigation, its title and the person's profile. */
export function AppShell({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="md:flex">
      <Navigation />
      <main className="min-w-0 flex-1 px-5 pt-8 pb-28 md:px-12 md:pt-12 md:pb-16">
        <div className="max-w-2xl">
          <h1 className="mb-8 text-3xl font-semibold tracking-tight">{title}</h1>
          <div>
            <ProfileProvider>{children}</ProfileProvider>
          </div>
        </div>
      </main>
    </div>
  );
}
