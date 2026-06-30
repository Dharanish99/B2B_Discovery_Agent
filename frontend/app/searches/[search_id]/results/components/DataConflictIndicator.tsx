"use client";

import { AlertTriangle } from "lucide-react";
import type { DataConflict } from "@/types/lead";

function severityTone(severity?: string | null): string {
  if (severity === "high") return "border-rose-300 bg-rose-50 text-rose-900";
  if (severity === "medium") return "border-amber-300 bg-amber-50 text-amber-900";
  return "border-slate-300 bg-slate-50 text-slate-800";
}

function stringifyValues(values: DataConflict["values"]): string {
  if (!values) return "—";
  if (Array.isArray(values)) return values.map(String).filter(Boolean).join(" / ") || "—";
  if (typeof values === "object") return Object.values(values).map(String).filter(Boolean).join(" / ") || "—";
  return String(values);
}

export function DataConflictIndicator({
  data_conflicts,
  variant = "table",
}: {
  data_conflicts?: DataConflict[] | null;
  variant?: "table" | "detail";
}) {
  const conflicts = Array.isArray(data_conflicts) ? data_conflicts : [];

  if (conflicts.length === 0) {
    return variant === "detail" ? <p className="text-sm font-semibold text-[#253237]/52">No conflicts found.</p> : null;
  }

  if (variant === "table") {
    return (
      <span title="Review before outreach" className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2 py-1 text-xs font-black text-amber-900">
        <AlertTriangle className="h-3.5 w-3.5" />
        {conflicts.length}
      </span>
    );
  }

  return (
    <div className="space-y-3">
      {conflicts.map((conflict, index) => (
        <div key={`${conflict.field ?? "conflict"}-${index}`} className={`rounded-2xl border p-4 ${severityTone(conflict.severity)}`}>
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div className="min-w-0">
              <p className="text-sm font-black">{conflict.message || conflict.type || "Review before outreach"}</p>
              <p className="mt-1 text-xs font-semibold opacity-75">
                {[conflict.field, conflict.severity].filter(Boolean).join(" • ") || "Data conflict"}
              </p>
              <p className="mt-2 break-words text-xs font-semibold opacity-80">{stringifyValues(conflict.values)}</p>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
