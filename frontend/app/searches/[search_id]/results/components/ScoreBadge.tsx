"use client";

import type { LeadLabel } from "@/types/lead";

interface ScoreBadgeProps {
  score: number;
  label: LeadLabel;
}

export function ScoreBadge({ score }: ScoreBadgeProps) {
  return (
    <div className="inline-flex h-12 w-12 flex-col items-center justify-center rounded-2xl bg-[#253237] text-[#F7FBFC] shadow-[0_16px_32px_rgba(37,50,55,0.18)]" title={`Fit Score: ${score}/100`}>
      <span className="text-base font-black leading-none">{score}</span>
      <span className="mt-0.5 text-[9px] font-bold leading-none text-[#F7FBFC]/62">/100</span>
    </div>
  );
}
