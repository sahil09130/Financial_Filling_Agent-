"use client";

import { useEffect, useState } from "react";

import { type Citation, documentLabel, pageImageUrl, pdfUrl } from "@/lib/api";

/** The cited page, shown beside the chat (over it on small screens). */
export function SourcePanel({ citation, onClose }: { citation: Citation; onClose: () => void }) {
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <aside
      aria-label="Source page"
      className="animate-slide fixed inset-0 z-20 flex flex-col border-line bg-surface lg:static lg:w-[44%] lg:max-w-2xl lg:border-l"
    >
      <header className="flex items-center gap-3 border-b border-line px-5 py-3">
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium">{documentLabel(citation.document)}</p>
          <p className="text-sm text-muted">
            PDF page {citation.page}
            {citation.printed_page && ` · printed page ${citation.printed_page}`}
          </p>
        </div>
        <a href={pdfUrl(citation)} target="_blank" rel="noreferrer" className="text-sm text-accent hover:underline">
          Open PDF
        </a>
        <button onClick={onClose} aria-label="Close source" className="cursor-pointer rounded-lg px-2.5 py-1 text-muted hover:bg-line">
          ✕
        </button>
      </header>
      <div className="flex-1 overflow-auto bg-bg p-4">
        {state === "loading" && <p className="text-sm text-muted">Rendering page…</p>}
        {state === "failed" && <p className="text-sm text-muted">The page could not be shown.</p>}
        {/* eslint-disable-next-line @next/next/no-img-element -- rendered by our backend */}
        <img
          src={pageImageUrl(citation)}
          alt={`Page ${citation.page} of ${documentLabel(citation.document)}`}
          onLoad={() => setState("ready")}
          onError={() => setState("failed")}
          className={`w-full rounded-lg border border-line bg-white shadow-lg ${state === "ready" ? "" : "hidden"}`}
        />
      </div>
    </aside>
  );
}
