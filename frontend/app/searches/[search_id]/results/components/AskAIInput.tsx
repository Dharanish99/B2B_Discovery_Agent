"use client";

const MAX_CHARS = 500;

const SUGGESTED_QUESTIONS = [
  "Which leads should I contact first?",
  "Which industry segment has the most hot leads?",
  "Which leads have complete contact information?",
  "Summarise the top 5 leads for me.",
  "Why are some leads ranked higher than others?",
] as const;

interface AskAIInputProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  loading: boolean;
}

export function AskAIInput({ value, onChange, onSubmit, loading }: AskAIInputProps) {
  const remaining = MAX_CHARS - value.length;
  const isOverLimit = remaining < 0;
  const canSubmit = value.trim().length > 0 && !isOverLimit && !loading;

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && canSubmit) {
      e.preventDefault();
      onSubmit();
    }
  }

  function handleChipClick(q: string) {
    onChange(q);
    // Auto-submit on chip click — slight delay to let state update
    setTimeout(onSubmit, 10);
  }

  return (
    <div className="space-y-3">
      {/* Suggestion chips */}
      <div className="flex flex-wrap gap-2">
        {SUGGESTED_QUESTIONS.map((q) => (
          <button
            key={q}
            onClick={() => handleChipClick(q)}
            disabled={loading}
            className="px-3 py-1.5 rounded-full bg-slate-800 hover:bg-violet-500/20 hover:border-violet-500/50 border border-slate-700 text-slate-400 hover:text-violet-300 text-xs font-medium transition-all duration-150 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            {q}
          </button>
        ))}
      </div>

      {/* Textarea */}
      <div className="relative">
        <textarea
          id="ask-ai-textarea"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          rows={3}
          placeholder="Ask a question about your search results…"
          disabled={loading}
          className={`w-full px-4 py-3 pr-20 rounded-xl bg-slate-800/80 border text-slate-200 placeholder-slate-600 text-sm resize-none focus:outline-none focus:ring-2 transition-all duration-150 ${
            isOverLimit
              ? "border-red-500/60 focus:ring-red-500/30"
              : "border-slate-700 focus:ring-violet-500/30 focus:border-violet-500/50"
          } disabled:opacity-50`}
        />

        {/* Character counter */}
        <span
          className={`absolute bottom-3 right-3 text-xs font-mono ${
            isOverLimit
              ? "text-red-400"
              : remaining <= 50
              ? "text-amber-400"
              : "text-slate-600"
          }`}
        >
          {remaining}
        </span>
      </div>

      {/* Submit button */}
      <div className="flex justify-end">
        <button
          id="ask-ai-submit"
          onClick={onSubmit}
          disabled={!canSubmit}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:opacity-40 disabled:cursor-not-allowed text-white text-sm font-medium transition-all duration-150 active:scale-95"
        >
          {loading ? (
            <>
              <svg className="w-4 h-4 animate-spin" viewBox="0 0 24 24" fill="none">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
              Asking…
            </>
          ) : (
            <>
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
              </svg>
              Ask
            </>
          )}
        </button>
      </div>
    </div>
  );
}
