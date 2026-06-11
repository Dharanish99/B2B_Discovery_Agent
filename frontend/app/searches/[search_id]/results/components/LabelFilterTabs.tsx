"use client";

import type { Lead, LeadLabel } from "@/types/lead";

type FilterTab = "All" | LeadLabel;

const ALL_TABS: FilterTab[] = ["All", "hot", "warm", "low_priority", "not_relevant"];

const TAB_DISPLAY: Record<FilterTab, string> = {
  All: "All",
  hot: "Hot Lead",
  warm: "Warm Lead",
  low_priority: "Low Priority",
  not_relevant: "Not Relevant",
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
            className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm font-black transition-all duration-150 ${isActive ? "border-[#253237] bg-[#253237] text-[#F7FBFC]" : "border-[#769FCD]/45 bg-[#F7FBFC]/70 text-[#253237]/62 hover:border-[#769FCD] hover:text-[#253237]"}`}
          >
            {TAB_DISPLAY[tab]}
            <span className={`inline-flex h-5 min-w-[20px] items-center justify-center rounded-full px-1 text-xs font-black ${isActive ? "bg-[#F7FBFC]/18 text-[#F7FBFC]" : "bg-[#769FCD]/18 text-[#253237]/58"}`}>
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
