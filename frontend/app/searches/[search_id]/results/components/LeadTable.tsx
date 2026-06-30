"use client";

import { useState } from "react";
import type { Lead } from "@/types/lead";
import { LeadTableRow } from "./LeadTableRow";
import { LabelFilterTabs, filterLeads, type FilterTab } from "./LabelFilterTabs";
import { AdvancedLeadFilters, filterByIntelligence, type IntelligenceFilter } from "./AdvancedLeadFilters";

interface LeadTableProps {
  leads: Lead[];
  loading?: boolean;
  onLeadClick: (lead: Lead) => void;
}

const COLUMNS = [
  { key: "rank", label: "#", width: "w-10" },
  { key: "business_name", label: "Business Name", width: "" },
  { key: "category", label: "Category", width: "w-32" },
  { key: "location", label: "Location", width: "w-28" },
  { key: "contact", label: "Contact", width: "w-52" },
  { key: "sources", label: "Sources", width: "w-52" },
  { key: "fit_score", label: "Fit Score", width: "w-20" },
  { key: "source_trust", label: "Source Trust", width: "w-32" },
  { key: "label", label: "Lead Quality", width: "w-36" },
  { key: "match_reason", label: "Why This Lead", width: "w-60" },
  { key: "warnings", label: "Warnings", width: "w-28" },
] as const;

function SkeletonRows() {
  return (
    <>
      {Array.from({ length: 5 }).map((_, i) => (
        <tr key={i} className="border-b border-[#769FCD]/24">
          {COLUMNS.map((col) => (
            <td key={col.key} className="px-4 py-4">
              <div className="h-4 animate-pulse rounded-full bg-[#769FCD]/20" style={{ width: `${60 + (i * 13 + col.key.length * 7) % 40}%` }} />
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}

function EmptyState({ hasFilter, activeIntelligenceFilter }: { hasFilter: boolean; activeIntelligenceFilter: IntelligenceFilter }) {
  const message = activeIntelligenceFilter === "high_trust"
    ? "No high-trust leads yet. Some leads may only appear in one source or may need more enrichment."
    : hasFilter
      ? "No leads found for this filter."
      : "Search completed, but no qualified leads were found. Try broadening the location, adding more target industries, or using Deep Search.";
  return (
    <tr>
      <td colSpan={COLUMNS.length} className="px-4 py-16 text-center">
        <div className="flex flex-col items-center gap-3">
          <div className="rounded-2xl bg-[#253237] px-4 py-3 text-sm font-black text-[#F7FBFC]">No rows</div>
          <p className="max-w-lg text-sm font-bold leading-6 text-[#253237]/60">{message}</p>
          {hasFilter && <p className="text-xs font-semibold text-[#253237]/60">Try switching to All to see every lead</p>}
        </div>
      </td>
    </tr>
  );
}

export function LeadTable({ leads, loading = false, onLeadClick }: LeadTableProps) {
  const [activeTab, setActiveTab] = useState<FilterTab>("All");
  const [activeIntelligenceFilter, setActiveIntelligenceFilter] = useState<IntelligenceFilter>("all");
  const labelFilteredLeads = filterLeads(leads, activeTab);
  const filteredLeads = filterByIntelligence(labelFilteredLeads, activeIntelligenceFilter);
  const hasFilter = activeTab !== "All" || activeIntelligenceFilter !== "all";

  return (
    <section className="space-y-4">
      <div className="flex flex-col justify-between gap-3">
        <LabelFilterTabs leads={leads} activeTab={activeTab} onTabChange={setActiveTab} />
        <div className="flex flex-col justify-between gap-3 lg:flex-row lg:items-center">
          <AdvancedLeadFilters leads={labelFilteredLeads} activeFilter={activeIntelligenceFilter} onFilterChange={setActiveIntelligenceFilter} />
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#253237]/60">
            Showing <span className="text-[#253237]">{filteredLeads.length}</span> of <span className="text-[#253237]">{leads.length}</span>
          </p>
        </div>
      </div>

      <div className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-max" role="table">
            <thead className="sticky top-0 z-10 bg-[#253237]">
              <tr>
                {COLUMNS.map((col) => (
                  <th key={col.key} scope="col" className={`px-4 py-3 text-left text-xs font-black uppercase tracking-[0.16em] text-[#F7FBFC]/72 whitespace-nowrap ${col.width}`}>
                    {col.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading ? <SkeletonRows /> : filteredLeads.length === 0 ? <EmptyState hasFilter={hasFilter} activeIntelligenceFilter={activeIntelligenceFilter} /> : filteredLeads.map((lead) => <LeadTableRow key={lead.id} lead={lead} onClick={onLeadClick} />)}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
