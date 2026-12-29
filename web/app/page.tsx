"use client";

import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";

import { Message, type Turn } from "@/components/Message";
import { SourcePanel } from "@/components/SourcePanel";
import { ask, type Citation, documentLabel, getDocuments } from "@/lib/api";

const DEMO_EXAMPLES = [
  ["Lookup", "What was consolidated revenue from operations in FY2024-25?"],
  ["Calculation", "By what percentage did consolidated revenue grow from FY2024-25 to FY2025-26?"],
  ["Explanation", "Why did consolidated revenue change in FY2025-26?"],
  ["Not in the reports", "What was the chief executive's salary in FY2024-25?"],
];

export default function Home() {
  const [documents, setDocuments] = useState<string[] | null>(null);
  const [offline, setOffline] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState<Citation | null>(null);
  const nextId = useRef(0);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    getDocuments().then(setDocuments, () => setOffline(true));
  }, []);

  useEffect(() => {
    if (turns.length) end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  const closeSource = useCallback(() => setSource(null), []);

  async function send(question: string, id = nextId.current++) {
    setBusy(true);
    setDraft("");
    const update = (turn: Turn) =>
      setTurns((all) =>
        all.some((t) => t.id === id) ? all.map((t) => (t.id === id ? turn : t)) : [...all, turn],
      );
    update({ id, question });
    try {
      update({ id, question, answer: await ask(question) });
    } catch (error) {
      update({ id, question, error: error instanceof Error ? error.message : "Request failed." });
    } finally {
      setBusy(false);
    }
  }

  function submit(event?: FormEvent) {
    event?.preventDefault();
    const question = draft.trim();
    if (!question || busy) return;
    // A reply to a clarifying question is joined to the question it was about.
    const last = turns.at(-1);
    send(last?.answer?.clarification ? `${last.question} (${question})` : question);
  }

  const demo = documents?.some((d) => d.startsWith("zentara")) ?? false;

  return (
    <div className="flex h-dvh">
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-line px-5 py-3">
          <span aria-hidden className="grid size-9 place-items-center rounded-xl bg-gradient-to-br from-accent to-teal-500 font-semibold text-white">
            ₹
          </span>
          <div className="min-w-0 flex-1">
            <h1 className="font-semibold tracking-tight">Filing Agent</h1>
            <p className="truncate text-xs text-muted">
              {offline
                ? "Backend offline"
                : documents
                  ? `${documents.length} reports indexed`
                  : "Connecting…"}
            </p>
          </div>
          {demo && (
            <span className="rounded-full border border-amber-500/50 bg-amber-500/10 px-3 py-1 text-xs font-medium">
              Demo data<span className="hidden sm:inline"> · fictional company</span>
            </span>
          )}
          {turns.length > 0 && (
            <button
              onClick={() => { setTurns([]); setSource(null); }}
              disabled={busy}
              className="cursor-pointer rounded-lg border border-line px-3 py-1.5 text-sm hover:border-accent disabled:opacity-50"
            >
              New chat
            </button>
          )}
        </header>

        <main className="flex-1 overflow-y-auto px-5">
          <div className="mx-auto max-w-2xl space-y-8 py-8">
            {turns.length === 0 && (
              <section className="animate-rise pt-[8vh]">
                <h2 className="bg-gradient-to-r from-ink to-accent bg-clip-text text-4xl font-semibold tracking-tight text-transparent sm:text-5xl">
                  Ask the annual report.
                </h2>
                <p className="mt-3 text-lg text-muted">
                  Every answer links to the page it came from. No source, no answer.
                </p>
                {demo && (
                  <ul className="mt-8 grid gap-3 sm:grid-cols-2">
                    {DEMO_EXAMPLES.map(([kind, question]) => (
                      <li key={question}>
                        <button
                          onClick={() => send(question)}
                          className="h-full w-full cursor-pointer rounded-2xl border border-line bg-surface p-4 text-left transition hover:-translate-y-0.5 hover:border-accent hover:shadow-lg"
                        >
                          <span className="text-xs font-medium tracking-wide text-accent uppercase">{kind}</span>
                          <span className="mt-1.5 block text-sm leading-snug">{question}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                {documents && (
                  <p className="mt-6 text-sm text-muted">
                    {documents.map(documentLabel).join(" · ") || "No reports indexed yet."}
                  </p>
                )}
              </section>
            )}
            {turns.map((turn) => (
              <Message
                key={turn.id}
                turn={turn}
                selected={source}
                onSelect={setSource}
                onRetry={(t) => !busy && send(t.question, t.id)}
              />
            ))}
            <div ref={end} />
          </div>
        </main>

        <form onSubmit={submit} className="px-5 pb-4">
          <div className="mx-auto flex max-w-2xl items-end gap-2 rounded-2xl border border-line bg-surface p-2 shadow-lg focus-within:border-accent">
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  submit();
                }
              }}
              rows={1}
              maxLength={500}
              aria-label="Your question"
              placeholder="Ask about revenue, profit, people…"
              className="max-h-40 flex-1 resize-none bg-transparent px-3 py-2 outline-none [field-sizing:content]"
              autoFocus
            />
            <button
              disabled={busy || !draft.trim()}
              aria-label="Send"
              className="grid size-10 cursor-pointer place-items-center rounded-xl bg-accent text-lg text-white transition hover:brightness-110 disabled:cursor-default disabled:opacity-40"
            >
              ↑
            </button>
          </div>
          <p className="mt-2 text-center text-xs text-muted">
            Each question is answered on its own, apart from replies to a clarification. Check figures against the cited page.
          </p>
        </form>
      </div>

      {source && (
        <SourcePanel
          key={`${source.document}-${source.page}`}
          citation={source}
          onClose={closeSource}
        />
      )}
    </div>
  );
}
