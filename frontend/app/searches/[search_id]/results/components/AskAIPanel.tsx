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

export function AskAIPanel({ searchId, isOpen, onClose }: AskAIPanelProps) {
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState<QAExchange[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const lastQuestion = useRef<string>("");

  useEffect(() => {
    if (isOpen && panelRef.current) panelRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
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
      setHistory((prev) => [...prev, { question: q, answer: resp.answer, timestamp: new Date() }]);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Couldn't get an answer. Please try again.";
      setError(msg);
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
    <section id="ask-ai-panel" ref={panelRef} className="panel overflow-hidden">
      <div className="flex items-start justify-between gap-4 border-b border-[#769FCD]/35 px-5 py-4 sm:px-6">
        <div>
          <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/45">Ask AI</p>
          <h3 className="mt-1 text-xl font-black tracking-[-0.04em] text-[#253237]">Ask about these results</h3>
          <p className="mt-1 text-xs font-semibold text-[#253237]/48">Grounded in the current search data only.</p>
        </div>
        <button id="ask-ai-close-button" onClick={onClose} className="rounded-full px-3 py-1.5 text-sm font-black text-[#253237]/55 hover:bg-[#769FCD]/18 hover:text-[#253237]">×</button>
      </div>
      <div className="px-5 py-5 sm:px-6"><AskAIResponse history={history} loading={loading} error={error} onRetry={handleRetry} /></div>
      <div className="border-t border-[#769FCD]/35" />
      <div className="px-5 py-5 sm:px-6"><AskAIInput value={question} onChange={setQuestion} onSubmit={handleSubmit} loading={loading} /></div>
    </section>
  );
}
