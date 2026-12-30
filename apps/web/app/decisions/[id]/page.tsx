import type { Metadata } from "next";
import { DecisionPage } from "./decision-page";

export const metadata: Metadata = { title: "Decision" };

export default async function Page({ params }: PageProps<"/decisions/[id]">) {
  const { id } = await params;
  return <DecisionPage key={id} id={id} />;
}
