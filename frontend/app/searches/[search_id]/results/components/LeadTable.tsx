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
  { key: "rank",             label: "#",                   width: "w-10" },
  { key: "business_name",   label: "Business Name",        width: "" },
  { key: "category",        label: "Category",             width: "w-32" },
  { key: "location",        label: "Location",             width: "w-28" },
  { key: "phone",           label: "Phone",                width: "w-36" },
  { key: "email",           label: "Email",                width: "w-44" },
  { key: "website",         label: "Website",              width: "w-36" },
  { key: "fit_score",       label: "Fit Score",            width: "w-20" },
  { key: "label",           label: "Lead Quality",         width: "w-36" },
  { key: "match_reason",    label: "Why This Lead",        width: "w-60" },
  { key: "suggested_action",label: "Recommended Action",   width: "w-48" },
] as const;

function SkeletonRows() {
  return (
    <>
      {Array.from({ length: 5 }).map((_, i) => (
        <tr key={i} className="border-b border-slate-800/40">
          {COLUMNS.map((col) => (
            <td key={col.key} className="px-4 py-3.5">
              <div className="h-4 bg-slate-800 rounded animate-pulse" style={{ width: `${60 + (i * 13 + col.key.length * 7) % 40}%` }} />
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
          <div className="w-12 h-12 rounded-2xl bg-slate-800 flex items-center justify-center">
            <svg className="w-6 h-6 text-slate-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M20 13V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7m16 0v5a2 2 0 01-2 2H6a2 2 0 01-2-2v-5m16 0h-2.586a1 1 0 00-.707.293l-2.414 2.414a1 1 0 01-.707.293h-3.172a1 1 0 01-.707-.293l-2.414-2.414A1 1 0 006.586 13H4" />
            </svg>
          </div>
          <p className="text-slate-400 text-sm font-medium">
            {hasFilter ? "No leads found for this filter" : "No leads found"}
          </p>
          {hasFilter && (
            <p className="text-slate-600 text-xs">Try switching to "All" to see every lead</p>
          )}
        </div>
      </td>
    </tr>
  );
}

export function LeadTable({ leads, loading = false, onLeadClick }: LeadTableProps) {
  const [activeTab, setActiveTab] = useState<FilterTab>("All");

  const filteredLeads = filterLeads(leads, activeTab);

  return (
    <div className="space-y-4">
      {/* Filter tabs + count */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <LabelFilterTabs
          leads={leads}
          activeTab={activeTab}
          onTabChange={setActiveTab}
        />
        <p className="text-slate-500 text-xs shrink-0">
          Showing <span className="text-slate-300 font-medium">{filteredLeads.length}</span> of{" "}
          <span className="text-slate-300 font-medium">{leads.length}</span> leads
        </p>
      </div>

      {/* Table */}
      <div className="bg-slate-900/60 backdrop-blur-xl border border-slate-800/60 rounded-2xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-max" role="table">
            <thead className="sticky top-0 z-10 bg-slate-950">
              <tr className="border-b border-slate-800/60">
                {COLUMNS.map((col) => (
                  <th
                    key={col.key}
                    scope="col"
                    className={`px-4 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wide whitespace-nowrap ${col.width}`}
                  >
                    {col.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <SkeletonRows />
              ) : filteredLeads.length === 0 ? (
                <EmptyState hasFilter={activeTab !== "All"} />
              ) : (
                filteredLeads.map((lead) => (
                  <LeadTableRow
                    key={lead.id}
                    lead={lead}
                    onClick={onLeadClick}
                  />
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
