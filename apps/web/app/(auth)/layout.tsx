import type { ReactNode } from "react";
import { Brand } from "@/components/shell/brand";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-md flex-col gap-6 px-5 py-8 sm:justify-center">
      <Brand />
      <div className="flex flex-col gap-5 sm:rounded-2xl sm:border sm:border-line sm:bg-surface sm:p-8">
        {children}
      </div>
    </main>
  );
}
