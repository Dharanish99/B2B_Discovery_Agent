"use client";

import type { Lead } from "@/types/lead";
import { getLeadSources } from "./SourceBadges";

interface SummaryCardsProps {
  rawLeadsFound: number;
  qualifiedLeads: number;
  duplicatesRemoved: number;
  hotLeadsCount: number;
  warmLeadsCount: number;
  lowPriorityCount: number;
  leads?: Lead[];
  forumSignalsCount?: number | null;
  loading?: boolean;
}

interface CardDef {
  label: string;
  value: number;
  note: string;
}

function SkeletonCard() {
  return (
    <div className="panel-soft animate-pulse p-5">
      <div className="h-4 w-2/3 rounded-full bg-[#769FCD]/24" />
      <div className="mt-4 h-9 w-1/2 rounded-full bg-[#769FCD]/20" />
    </div>
  );
}

function MetricCard({ label, value, note }: CardDef) {
  return (
    <div className="panel-soft p-5 transition-transform duration-200 hover:-translate-y-1">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-xs font-black uppercase tracking-[0.17em] text-[#253237]/45">{label}</p>
          <p className="mt-2 text-4xl font-black leading-none tracking-[-0.065em] text-[#253237] tabular-nums">{value.toLocaleString()}</p>
        </div>
        <span className="h-3 w-3 rounded-full bg-[#769FCD]" />
      </div>
      <p className="mt-4 text-xs font-semibold leading-5 text-[#253237]/55">{note}</p>
    </div>
  );
}

export function SummaryCards({
  rawLeadsFound,
  qualifiedLeads,
  duplicatesRemoved,
  hotLeadsCount,
  warmLeadsCount,
  lowPriorityCount,
  leads = [],
  forumSignalsCount = null,
  loading = false,
}: SummaryCardsProps) {
  if (loading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, i) => <SkeletonCard key={i} />)}
      </div>
    );
  }

  const cards: CardDef[] = [
    { label: "Raw Leads", value: rawLeadsFound, note: "Candidates collected before qualification." },
    { label: "Qualified", value: qualifiedLeads, note: "Leads kept after scoring and filtering." },
    { label: "Duplicates", value: duplicatesRemoved, note: "Repeated businesses removed from the set." },
    { label: "Hot Leads", value: hotLeadsCount, note: "Strongest immediate prospects." },
    { label: "Warm Leads", value: warmLeadsCount, note: "Useful leads that may need review." },
    { label: "Low Priority", value: lowPriorityCount, note: "Valid, but less aligned with the profile." },
  ];
  const intelligenceCards: CardDef[] = [
    {
      label: "Multi-source",
      value: leads.filter((lead) => getLeadSources(lead.sources_found, lead.source_type, lead.source_platform).length >= 2).length,
      note: "Businesses confirmed by two or more sources.",
    },
    {
      label: "High Trust",
      value: leads.filter((lead) => (lead.source_confidence ?? 0) >= 80).length,
      note: "Leads with strong source completeness.",
    },
    {
      label: "Conflicts",
      value: leads.filter((lead) => (lead.data_conflicts?.length ?? 0) > 0).length,
      note: "Leads needing review before outreach.",
    },
    {
      label: "Enriched",
      value: leads.filter((lead) => lead.enrichment_status === "enriched").length,
      note: "Leads with completed enrichment.",
    },
    {
      label: "Emails Found",
      value: leads.filter((lead) => Boolean(lead.email)).length,
      note: "Qualified leads with an email address.",
    },
    {
      label: "Forum Signals",
      value: forumSignalsCount ?? 0,
      note: "Market insights kept separate from leads.",
    },
  ];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {cards.map((card) => <MetricCard key={card.label} {...card} />)}
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
        {intelligenceCards.map((card) => <MetricCard key={card.label} {...card} />)}
      </div>
    </div>
  );
}
