import type { Metadata } from "next";
import { ResetPassword } from "@/components/shell/auth/reset-password";

export const metadata: Metadata = { title: "Set a new password" };

export default async function ResetPasswordPage({ searchParams }: PageProps<"/auth/reset-password">) {
  const { token } = await searchParams;
  return <ResetPassword token={typeof token === "string" ? token : undefined} />;
}
