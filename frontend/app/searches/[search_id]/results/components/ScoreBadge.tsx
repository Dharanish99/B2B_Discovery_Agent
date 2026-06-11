"use client";

import type { LeadLabel } from "@/types/lead";

interface ScoreBadgeProps {
  score: number;
  label: LeadLabel;
}

const SCORE_STYLES: Record<LeadLabel, string> = {
  hot:          "bg-rose-600 text-white shadow-rose-500/30",
  warm:         "bg-amber-500 text-white shadow-amber-500/30",
  low_priority: "bg-slate-500 text-white shadow-slate-500/20",
  not_relevant: "bg-gray-400 text-white shadow-gray-400/20",
};

export function ScoreBadge({ score, label }: ScoreBadgeProps) {
  const styles = SCORE_STYLES[label] ?? "bg-slate-500 text-white shadow-slate-500/20";
  return (
    <div
      className={`inline-flex flex-col items-center justify-center w-12 h-12 rounded-xl shadow-lg ${styles}`}
      title={`Fit Score: ${score}/100`}
    >
      <span className="text-base font-bold leading-none">{score}</span>
      <span className="text-[9px] opacity-80 leading-none mt-0.5">/100</span>
    </div>
  );
}
