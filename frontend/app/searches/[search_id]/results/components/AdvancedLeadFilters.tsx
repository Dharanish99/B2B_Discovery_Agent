"use client";

import type { Lead } from "@/types/lead";
import { getLeadSources } from "./SourceBadges";
import { hasStartupData } from "./StartupInfoPanel";

export type IntelligenceFilter =
  | "all"
  | "multi_source"
  | "high_trust"
  | "has_email"
  | "has_website"
  | "has_conflicts"
  | "startup";

const FILTERS: Array<{ key: IntelligenceFilter; label: string }> = [
  { key: "all", label: "All Sources" },
  { key: "multi_source", label: "Multi-source" },
  { key: "high_trust", label: "High Trust" },
  { key: "has_email", label: "Has Email" },
  { key: "has_website", label: "Has Website" },
  { key: "has_conflicts", label: "Has Conflicts" },
  { key: "startup", label: "Startup Leads" },
];

export function filterByIntelligence(leads: Lead[], filter: IntelligenceFilter): Lead[] {
  if (filter === "all") return leads;
  return leads.filter((lead) => {
    if (filter === "multi_source") return getLeadSources(lead.sources_found, lead.source_type, lead.source_platform).length >= 2;
    if (filter === "high_trust") return (lead.source_confidence ?? 0) >= 80;
    if (filter === "has_email") return Boolean(lead.email);
    if (filter === "has_website") return Boolean(lead.website);
    if (filter === "has_conflicts") return (lead.data_conflicts?.length ?? 0) > 0;
    if (filter === "startup") return hasStartupData(lead);
    return true;
  });
}

function countByFilter(leads: Lead[], filter: IntelligenceFilter): number {
  return filterByIntelligence(leads, filter).length;
}

export function AdvancedLeadFilters({
  leads,
  activeFilter,
  onFilterChange,
}: {
  leads: Lead[];
  activeFilter: IntelligenceFilter;
  onFilterChange: (filter: IntelligenceFilter) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2" aria-label="Filter leads by source intelligence">
      {FILTERS.map((filter) => {
        const active = activeFilter === filter.key;
        const count = countByFilter(leads, filter.key);
        return (
          <button
            key={filter.key}
            type="button"
            onClick={() => onFilterChange(filter.key)}
            className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-black transition-colors ${active ? "border-[#253237] bg-[#253237] text-[#F7FBFC]" : "border-[#769FCD]/40 bg-[#F7FBFC]/70 text-[#253237]/60 hover:border-[#769FCD] hover:text-[#253237]"}`}
          >
            {filter.label}
            <span className={`rounded-full px-1.5 py-0.5 text-[10px] ${active ? "bg-[#F7FBFC]/18" : "bg-[#769FCD]/18"}`}>{count}</span>
          </button>
        );
      })}
    </div>
  );
}
