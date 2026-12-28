import type { Metadata } from "next";
import { SignUp } from "@/components/shell/auth/sign-up";

export const metadata: Metadata = { title: "Create your account" };

export default function SignUpPage() {
  return <SignUp />;
}
