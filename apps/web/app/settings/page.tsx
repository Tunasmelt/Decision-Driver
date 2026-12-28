import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AppShell } from "@/components/shell/app-shell";
import { DeleteAccount } from "./delete-account";
import { ExportLinks } from "./export-links";
import { ProfileForm } from "./profile-form";
import { SignInSessions } from "./sign-in-sessions";

export const metadata: Metadata = { title: "Settings" };

function Section({ title, about, children }: { title: string; about?: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4 border-t border-line py-8 first:border-t-0 first:pt-0">
      <div>
        <h2 className="text-lg font-semibold">{title}</h2>
        {about && <p className="text-muted">{about}</p>}
      </div>
      {children}
    </section>
  );
}

export default function SettingsPage() {
  return (
    <AppShell title="Settings">
      <Section title="Profile">
        <ProfileForm />
      </Section>
      <Section title="Sign-in Sessions" about="The devices signed in to your account.">
        <SignInSessions />
      </Section>
      <Section title="Your data" about="Download everything you have in HowSure.">
        <ExportLinks />
      </Section>
      <Section title="Delete account" about="Your account and everything in it, for good.">
        <div>
          <DeleteAccount />
        </div>
      </Section>
    </AppShell>
  );
}
