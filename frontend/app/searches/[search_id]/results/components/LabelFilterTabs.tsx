"use client";

import type { Lead, LeadLabel } from "@/types/lead";
import { LABEL_DISPLAY } from "@/types/lead";

type FilterTab = "All" | LeadLabel;

const ALL_TABS: FilterTab[] = [
  "All",
  "hot",
  "warm",
  "low_priority",
  "not_relevant",
];

/** Human-readable tab labels shown in the UI. */
const TAB_DISPLAY: Record<FilterTab, string> = {
  All:          "All",
  hot:          "Hot Lead",
  warm:         "Warm Lead",
  low_priority: "Low Priority",
  not_relevant: "Not Relevant",
};

const TAB_ACTIVE: Record<FilterTab, string> = {
  All:          "bg-slate-700 text-white border-slate-600",
  hot:          "bg-rose-600 text-white border-rose-500",
  warm:         "bg-amber-500 text-white border-amber-400",
  low_priority: "bg-slate-600 text-white border-slate-500",
  not_relevant: "bg-gray-600 text-white border-gray-500",
};

const TAB_INACTIVE: Record<FilterTab, string> = {
  All:          "text-slate-400 border-slate-700 hover:text-white hover:border-slate-600",
  hot:          "text-rose-400 border-slate-700 hover:border-rose-700",
  warm:         "text-amber-400 border-slate-700 hover:border-amber-700",
  low_priority: "text-slate-400 border-slate-700 hover:border-slate-600",
  not_relevant: "text-gray-500 border-slate-700 hover:border-gray-600",
};

interface LabelFilterTabsProps {
  leads: Lead[];
  activeTab: FilterTab;
  onTabChange: (tab: FilterTab) => void;
}

function countByLabel(leads: Lead[], label: FilterTab): number {
  if (label === "All") return leads.length;
  return leads.filter((l) => l.label === label).length;
}

export function LabelFilterTabs({ leads, activeTab, onTabChange }: LabelFilterTabsProps) {
  return (
    <div className="flex flex-wrap gap-2" role="tablist" aria-label="Filter leads by label">
      {ALL_TABS.map((tab) => {
        const count = countByLabel(leads, tab);
        const isActive = tab === activeTab;
        return (
          <button
            key={tab}
            role="tab"
            aria-selected={isActive}
            id={`filter-tab-${tab.replace(/\s+/g, "-").toLowerCase()}`}
            onClick={() => onTabChange(tab)}
            className={`
              inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border text-sm font-medium
              transition-all duration-150
              ${isActive ? TAB_ACTIVE[tab] : TAB_INACTIVE[tab]}
            `}
          >
            {TAB_DISPLAY[tab]}
            <span
              className={`
                inline-flex items-center justify-center min-w-[20px] h-5 px-1 rounded-full text-xs font-bold
                ${isActive ? "bg-white/20 text-white" : "bg-slate-800 text-slate-400"}
              `}
            >
              {count}
            </span>
          </button>
        );
      })}
    </div>
  );
}

export function filterLeads(leads: Lead[], tab: FilterTab): Lead[] {
  if (tab === "All") return leads;
  return leads.filter((l) => l.label === tab);
}

export type { FilterTab };
