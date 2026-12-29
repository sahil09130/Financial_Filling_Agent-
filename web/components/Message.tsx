import { type Answer, type Citation, documentLabel, formatValue } from "@/lib/api";

export type Turn = { id: number; question: string; answer?: Answer; error?: string };

type Props = {
  turn: Turn;
  selected: Citation | null;
  onSelect: (citation: Citation) => void;
  onRetry: (turn: Turn) => void;
};

export function Message({ turn, selected, onSelect, onRetry }: Props) {
  const { question, answer, error } = turn;
  return (
    <article className="animate-rise space-y-4">
      <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-accent px-4 py-2.5 text-white shadow-sm">
        {question}
      </p>

      {!answer && !error && (
        <div role="status" className="space-y-2.5 rounded-2xl border border-line bg-surface p-5">
          <p className="text-sm text-muted">Searching the reports…</p>
          <div className="h-3 w-4/5 animate-pulse rounded-full bg-line" />
          <div className="h-3 w-3/5 animate-pulse rounded-full bg-line" />
        </div>
      )}

      {error && (
        <div role="alert" className="rounded-2xl border border-red-500/40 bg-red-500/10 p-4 text-sm">
          <p>{error}</p>
          <button onClick={() => onRetry(turn)} className="mt-2 font-medium text-accent hover:underline">
            Try again
          </button>
        </div>
      )}

      {answer?.clarification && (
        <div className="rounded-2xl border border-accent/40 bg-accent/10 p-5">
          <p className="font-medium">{answer.text}</p>
          <p className="mt-1 text-sm text-muted">Reply below and I will add it to your question.</p>
        </div>
      )}

      {answer && !answer.found && !answer.clarification && (
        <div className="rounded-2xl border border-amber-500/40 bg-amber-500/10 p-5">
          <p className="font-medium">{answer.text}</p>
          <p className="mt-1 text-sm text-muted">
            The agent only answers when it can cite a page.
          </p>
        </div>
      )}

      {answer?.found && (
        <div className="rounded-2xl border border-line bg-surface p-5 shadow-sm">
          {answer.value !== null && answer.unit !== null && (
            <p className="mb-2 font-mono text-3xl font-semibold tracking-tight">
              {formatValue(answer.value, answer.unit)}
            </p>
          )}
          <p className="leading-relaxed">{answer.text}</p>
          {answer.calculation && (
            <p className="mt-3 rounded-xl bg-bg px-3 py-2 font-mono text-sm text-muted">
              <span className="mr-2 font-sans text-xs uppercase">Calculated</span>
              {answer.calculation}
            </p>
          )}
          <div className="mt-4 border-t border-line pt-3">
            <p className="mb-2 text-xs font-medium tracking-wide text-muted uppercase">Sources</p>
            <ul className="flex flex-wrap gap-2">
              {answer.citations.map((c) => {
                const active = selected?.document === c.document && selected.page === c.page;
                return (
                  <li key={`${c.document}-${c.page}`}>
                    <button
                      onClick={() => onSelect(c)}
                      aria-pressed={active}
                      className={`cursor-pointer rounded-full border px-3 py-1.5 text-sm transition ${
                        active
                          ? "border-accent bg-accent/15 text-accent"
                          : "border-line hover:-translate-y-0.5 hover:border-accent"
                      }`}
                    >
                      {documentLabel(c.document)}{" "}
                      <span className="ml-1 font-mono text-xs opacity-70">p. {c.page}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        </div>
      )}
    </article>
  );
}
