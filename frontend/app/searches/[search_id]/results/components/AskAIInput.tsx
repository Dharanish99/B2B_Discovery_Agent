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
    setTimeout(onSubmit, 10);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {SUGGESTED_QUESTIONS.map((q) => (
          <button key={q} onClick={() => handleChipClick(q)} disabled={loading} className="chip-muted transition-all hover:border-[#769FCD] hover:text-[#253237] disabled:cursor-not-allowed disabled:opacity-45">
            {q}
          </button>
        ))}
      </div>

      <div className="relative">
        <textarea
          id="ask-ai-textarea"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          rows={3}
          placeholder="Ask a question about your search results…"
          disabled={loading}
          className={`ui-input pr-20 resize-none ${isOverLimit ? "border-[#253237]" : ""} disabled:opacity-50`}
        />
        <span className={`absolute bottom-3 right-3 text-xs font-black ${isOverLimit ? "text-[#253237]" : "text-[#253237]/60"}`}>{remaining}</span>
      </div>

      <div className="flex justify-end">
        <button id="ask-ai-submit" onClick={onSubmit} disabled={!canSubmit} className="btn-primary px-5 py-2.5 text-sm">
          {loading ? "Asking…" : "Ask →"}
        </button>
      </div>
    </div>
  );
}
