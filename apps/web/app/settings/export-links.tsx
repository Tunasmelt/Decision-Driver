"use client";

import { useState, type MouseEvent } from "react";
import { answerOf, api } from "@/components/shell/api";
import { linkStyle } from "@/components/shell/auth/auth-form";
import { Problem } from "@/components/shell/form";

const formats = [
  { format: "json", label: "Export as JSON", file: "howsure-export.json" },
  { format: "csv", label: "Export as CSV", file: "howsure-export.zip" },
] as const;

function save(content: Blob, file: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(content);
  link.download = file;
  link.click();
  // The browser still reads from this address after the click.
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
}

export function ExportLinks() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();

  // The API needs the sign-in headers, which a plain link can't send.
  async function download(event: MouseEvent, { format, file }: (typeof formats)[number]) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setProblem(undefined);
    const exported = await answerOf(
      api.GET("/v1/export", { params: { query: { format } }, parseAs: "blob" }),
    );
    if (exported.data) save(exported.data, file);
    setProblem(exported.problem);
    setBusy(false);
  }

  return (
    <div>
      <div className="flex flex-wrap gap-x-6">
        {formats.map((each) => (
          <a
            key={each.format}
            href={`/api/v1/export?format=${each.format}`}
            onClick={(event) => download(event, each)}
            className={linkStyle}
          >
            {each.label}
          </a>
        ))}
      </div>
      <p role="status" className="text-sm text-muted">
        {busy && "Preparing your export…"}
      </p>
      {problem && <Problem>{problem}</Problem>}
    </div>
  );
}
