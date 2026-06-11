"use client";

import type { QAExchange } from "@/types/askAi";

interface AskAIResponseProps {
  history: QAExchange[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

function ThinkingIndicator() {
  return (
    <div className="flex items-center gap-2 text-sm font-black text-[#253237]">
      <span>Thinking</span>
      <span className="flex gap-1">
        {[0, 1, 2].map((i) => <span key={i} className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#769FCD]" style={{ animationDelay: `${i * 0.15}s` }} />)}
      </span>
    </div>
  );
}

function ExchangeBlock({ exchange, isCurrent }: { exchange: QAExchange; isCurrent: boolean }) {
  return (
    <div className={`space-y-3 ${!isCurrent ? "opacity-60" : ""}`}>
      <div className="rounded-2xl border border-[#769FCD]/35 bg-[#F7FBFC]/70 p-4">
        <p className="text-xs font-black uppercase tracking-[0.18em] text-[#253237]/45">Question</p>
        <p className="mt-2 text-sm font-semibold italic text-[#253237]/65">{exchange.question}</p>
      </div>
      <div className="rounded-2xl bg-[#253237] p-4 text-[#F7FBFC]">
        <p className="text-xs font-black uppercase tracking-[0.18em] text-[#F7FBFC]/55">Answer</p>
        <div className="mt-2 whitespace-pre-wrap text-sm leading-7 text-[#F7FBFC]/88">{exchange.answer}</div>
      </div>
    </div>
  );
}

export function AskAIResponse({ history, loading, error, onRetry }: AskAIResponseProps) {
  if (history.length === 0 && !loading && !error) {
    return (
      <div className="flex flex-col items-center gap-3 py-8 text-center">
        <span className="rounded-2xl bg-[#769FCD]/20 px-4 py-2 text-xs font-black uppercase tracking-[0.18em] text-[#253237]/55">Ready</span>
        <p className="max-w-sm text-xs font-semibold leading-5 text-[#253237]/48">Ask a question or click a suggestion above to get started.</p>
      </div>
    );
  }

  return (
    <div id="ask-ai-response-area" className="max-h-[400px] space-y-5 overflow-y-auto pr-1 scroll-smooth">
      {history.slice(0, -1).map((ex, i) => (
        <div key={i}>
          <ExchangeBlock exchange={ex} isCurrent={false} />
          <div className="mt-4 border-b border-[#769FCD]/35" />
        </div>
      ))}
      {history.length > 0 && <ExchangeBlock exchange={history[history.length - 1]} isCurrent={true} />}
      {loading && <ThinkingIndicator />}
      {error && (
        <div className="flex items-center gap-3 rounded-2xl border border-[#253237]/25 bg-[#253237]/6 p-3">
          <p className="flex-1 text-xs font-semibold text-[#253237]">{error}</p>
          <button onClick={onRetry} className="shrink-0 text-xs font-black text-[#253237] underline decoration-[#769FCD] underline-offset-4">Retry</button>
        </div>
      )}
    </div>
  );
}
