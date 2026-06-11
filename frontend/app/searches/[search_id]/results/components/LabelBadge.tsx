"use client";

import type { LeadLabel } from "@/types/lead";
import { LABEL_DISPLAY } from "@/types/lead";

interface LabelBadgeProps {
  label: LeadLabel;
  size?: "sm" | "md";
}

const LABEL_STYLES: Record<LeadLabel, string> = {
  hot:          "bg-rose-100 text-rose-700 border-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:border-rose-800",
  warm:         "bg-amber-100 text-amber-700 border-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:border-amber-800",
  low_priority: "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:border-slate-700",
  not_relevant: "bg-gray-50 text-gray-400 border-gray-200 dark:bg-gray-900/30 dark:text-gray-500 dark:border-gray-800",
};

const LABEL_DOTS: Record<LeadLabel, string> = {
  hot:          "bg-rose-500",
  warm:         "bg-amber-500",
  low_priority: "bg-slate-400",
  not_relevant: "bg-gray-300",
};

export function LabelBadge({ label, size = "sm" }: LabelBadgeProps) {
  const sizeClass = size === "md"
    ? "px-3 py-1 text-sm font-semibold"
    : "px-2 py-0.5 text-xs font-medium";

  const styles = LABEL_STYLES[label] ?? "bg-slate-100 text-slate-500 border-slate-200";
  const dot    = LABEL_DOTS[label]   ?? "bg-slate-400";

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border ${sizeClass} ${styles}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${dot}`} />
      {LABEL_DISPLAY[label] ?? label}
    </span>
  );
}
