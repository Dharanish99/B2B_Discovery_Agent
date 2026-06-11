"use client";

import { useState } from "react";
import type { Lead } from "@/types/lead";
import { LeadTableRow } from "./LeadTableRow";
import { LabelFilterTabs, filterLeads, type FilterTab } from "./LabelFilterTabs";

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
  { key: "phone", label: "Phone", width: "w-36" },
  { key: "email", label: "Email", width: "w-44" },
  { key: "website", label: "Website", width: "w-36" },
  { key: "fit_score", label: "Fit Score", width: "w-20" },
  { key: "label", label: "Lead Quality", width: "w-36" },
  { key: "match_reason", label: "Why This Lead", width: "w-60" },
  { key: "suggested_action", label: "Recommended Action", width: "w-48" },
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

function EmptyState({ hasFilter }: { hasFilter: boolean }) {
  return (
    <tr>
      <td colSpan={COLUMNS.length} className="px-4 py-16 text-center">
        <div className="flex flex-col items-center gap-3">
          <div className="rounded-2xl bg-[#253237] px-4 py-3 text-sm font-black text-[#F7FBFC]">No rows</div>
          <p className="text-sm font-bold text-[#253237]/58">{hasFilter ? "No leads found for this filter" : "No leads found"}</p>
          {hasFilter && <p className="text-xs font-semibold text-[#253237]/42">Try switching to All to see every lead</p>}
        </div>
      </td>
    </tr>
  );
}

export function LeadTable({ leads, loading = false, onLeadClick }: LeadTableProps) {
  const [activeTab, setActiveTab] = useState<FilterTab>("All");
  const filteredLeads = filterLeads(leads, activeTab);

  return (
    <section className="space-y-4">
      <div className="flex flex-col justify-between gap-3 lg:flex-row lg:items-center">
        <LabelFilterTabs leads={leads} activeTab={activeTab} onTabChange={setActiveTab} />
        <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#253237]/45">
          Showing <span className="text-[#253237]">{filteredLeads.length}</span> of <span className="text-[#253237]">{leads.length}</span>
        </p>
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
              {loading ? <SkeletonRows /> : filteredLeads.length === 0 ? <EmptyState hasFilter={activeTab !== "All"} /> : filteredLeads.map((lead) => <LeadTableRow key={lead.id} lead={lead} onClick={onLeadClick} />)}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
