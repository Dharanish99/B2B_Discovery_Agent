"use client";

import type { LeadLabel } from "@/types/lead";
import { LABEL_DISPLAY } from "@/types/lead";

interface LabelBadgeProps {
  label: LeadLabel;
  size?: "sm" | "md";
}

const LABEL_TONE: Record<LeadLabel, string> = {
  hot: "bg-[#253237] text-[#F7FBFC] border-[#253237]",
  warm: "bg-[#769FCD] text-[#253237] border-[#769FCD]",
  low_priority: "bg-[#769FCD]/18 text-[#253237] border-[#769FCD]/45",
  not_relevant: "bg-[#F7FBFC] text-[#253237]/48 border-[#253237]/18",
};

export function LabelBadge({ label, size = "sm" }: LabelBadgeProps) {
  const sizeClass = size === "md" ? "px-3 py-1 text-sm" : "px-2.5 py-1 text-xs";
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border font-black ${sizeClass} ${LABEL_TONE[label] ?? LABEL_TONE.low_priority}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current opacity-65" />
      {LABEL_DISPLAY[label] ?? label}
    </span>
  );
}
