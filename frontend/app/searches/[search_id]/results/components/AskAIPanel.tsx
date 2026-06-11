"use client";

import { useState, useCallback, useRef, useEffect } from "react";
import { postAskAI } from "@/lib/api/askAi";
import type { QAExchange } from "@/types/askAi";
import { AskAIInput } from "./AskAIInput";
import { AskAIResponse } from "./AskAIResponse";

interface AskAIPanelProps {
  searchId: string;
  isOpen: boolean;
  onClose: () => void;
}

/**
 * Ask AI Panel — Option A (inline, full-width section below the lead table).
 *
 * Opened/collapsed by the "Ask AI" button in the page header.
 * Each question is a single-turn call (stateless backend).
 * Session history is maintained in-memory and cleared on page refresh.
 */
export function AskAIPanel({ searchId, isOpen, onClose }: AskAIPanelProps) {
  const [question, setQuestion]   = useState("");
  const [history,  setHistory]    = useState<QAExchange[]>([]);
  const [loading,  setLoading]    = useState(false);
  const [error,    setError]      = useState<string | null>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const lastQuestion = useRef<string>("");

  // Scroll into view when opened
  useEffect(() => {
    if (isOpen && panelRef.current) {
      panelRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [isOpen]);

  const handleSubmit = useCallback(async () => {
    const q = question.trim();
    if (!q || loading) return;

    lastQuestion.current = q;
    setLoading(true);
    setError(null);
    setQuestion("");

    try {
      const resp = await postAskAI(searchId, q);
      setHistory((prev) => [
        ...prev,
        { question: q, answer: resp.answer, timestamp: new Date() },
      ]);
    } catch (err: unknown) {
      const msg =
        err instanceof Error
          ? err.message
          : "Couldn't get an answer. Please try again.";
      setError(msg);
      // Restore question so user can retry
      setQuestion(q);
    } finally {
      setLoading(false);
    }
  }, [question, loading, searchId]);

  const handleRetry = useCallback(() => {
    setQuestion(lastQuestion.current);
    setError(null);
  }, []);

  if (!isOpen) return null;

  return (
    <div
      id="ask-ai-panel"
      ref={panelRef}
      className="bg-slate-900/60 backdrop-blur-xl border border-violet-500/20 rounded-2xl overflow-hidden"
    >
      {/* Panel header */}
      <div className="flex items-center justify-between px-6 py-4 border-b border-slate-800/60">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-violet-500/20 flex items-center justify-center">
            <svg
              className="w-4 h-4 text-violet-400"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z"
              />
            </svg>
          </div>
          <div>
            <h3 className="text-white font-semibold text-sm">Ask AI about these results</h3>
            <p className="text-slate-500 text-xs">
              Grounded in your search data only · Session history clears on refresh
            </p>
          </div>
        </div>
        <button
          id="ask-ai-close-button"
          onClick={onClose}
          className="p-1.5 rounded-lg text-slate-500 hover:text-white hover:bg-slate-800 transition-colors"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      {/* Response area */}
      <div className="px-6 py-5">
        <AskAIResponse
          history={history}
          loading={loading}
          error={error}
          onRetry={handleRetry}
        />
      </div>

      {/* Divider */}
      <div className="border-t border-slate-800/60" />

      {/* Input area */}
      <div className="px-6 py-5">
        <AskAIInput
          value={question}
          onChange={setQuestion}
          onSubmit={handleSubmit}
          loading={loading}
        />
      </div>
    </div>
  );
}
