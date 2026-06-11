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
    <div className="flex items-center gap-2 text-violet-400 text-sm">
      <span className="font-medium">Thinking</span>
      <span className="flex gap-0.5">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className="w-1.5 h-1.5 rounded-full bg-violet-400 animate-bounce"
            style={{ animationDelay: `${i * 0.15}s` }}
          />
        ))}
      </span>
    </div>
  );
}

function ExchangeBlock({ exchange, isCurrent }: { exchange: QAExchange; isCurrent: boolean }) {
  return (
    <div className={`space-y-2 ${!isCurrent ? "opacity-60" : ""}`}>
      {/* Question */}
      <div className="flex items-start gap-2">
        <div className="w-5 h-5 rounded-full bg-slate-700 flex items-center justify-center shrink-0 mt-0.5">
          <svg className="w-3 h-3 text-slate-400" fill="currentColor" viewBox="0 0 20 20">
            <path fillRule="evenodd" d="M10 9a3 3 0 100-6 3 3 0 000 6zm-7 9a7 7 0 1114 0H3z" clipRule="evenodd" />
          </svg>
        </div>
        <p className="text-slate-400 text-sm italic">{exchange.question}</p>
      </div>
      {/* Answer */}
      <div className="flex items-start gap-2 pl-1">
        <div className="w-5 h-5 rounded-full bg-violet-500/20 flex items-center justify-center shrink-0 mt-0.5">
          <svg className="w-3 h-3 text-violet-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
          </svg>
        </div>
        <div className="text-slate-200 text-sm leading-relaxed whitespace-pre-wrap flex-1">
          {exchange.answer}
        </div>
      </div>
    </div>
  );
}

export function AskAIResponse({ history, loading, error, onRetry }: AskAIResponseProps) {
  if (history.length === 0 && !loading && !error) {
    return (
      <div className="flex flex-col items-center gap-2 py-8 text-slate-600">
        <svg className="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
        </svg>
        <p className="text-xs text-center">
          Ask a question or click a suggestion above to get started.
        </p>
      </div>
    );
  }

  return (
    <div
      id="ask-ai-response-area"
      className="max-h-[400px] overflow-y-auto pr-1 space-y-5 scroll-smooth"
    >
      {/* Past exchanges (muted) */}
      {history.slice(0, -1).map((ex, i) => (
        <div key={i}>
          <ExchangeBlock exchange={ex} isCurrent={false} />
          <div className="border-b border-slate-800/60 mt-4" />
        </div>
      ))}

      {/* Current exchange */}
      {history.length > 0 && (
        <ExchangeBlock exchange={history[history.length - 1]} isCurrent={true} />
      )}

      {/* Loading state */}
      {loading && <ThinkingIndicator />}

      {/* Error state */}
      {error && (
        <div className="flex items-center gap-3 p-3 rounded-xl bg-red-500/10 border border-red-500/20">
          <p className="text-red-300 text-xs flex-1">
            {error}
          </p>
          <button
            onClick={onRetry}
            className="text-xs text-red-400 hover:text-red-300 underline underline-offset-2 shrink-0"
          >
            Retry
          </button>
        </div>
      )}
    </div>
  );
}
