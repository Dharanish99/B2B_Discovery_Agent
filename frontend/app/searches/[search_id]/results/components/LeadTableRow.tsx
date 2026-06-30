"use client";

import type { Lead } from "@/types/lead";
import { LabelBadge } from "./LabelBadge";
import { SourceBadges } from "./SourceBadges";
import { SourceConfidenceBadge } from "./SourceConfidenceBadge";
import { DataConflictIndicator } from "./DataConflictIndicator";

interface LeadTableRowProps {
  lead: Lead;
  onClick: (lead: Lead) => void;
}

function Cell({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <td className={`px-4 py-4 text-sm ${className}`}>{children}</td>;
}

function Nil() {
  return <span className="select-none text-[#253237]/40">—</span>;
}

function ExternalLink({ url }: { url: string }) {
  let domain = url;
  try { domain = new URL(url).hostname; } catch {}
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="block max-w-[140px] truncate font-bold text-[#253237] underline decoration-[#769FCD] underline-offset-4 transition-colors hover:text-[#769FCD]"
      onClick={(e) => e.stopPropagation()}
      title={url}
    >
      {domain}
    </a>
  );
}

function ScoreDisplay({ score }: { score: number; label: string }) {
  return (
    <div className="inline-flex min-w-14 items-baseline justify-center rounded-xl border border-[#769FCD]/45 bg-[#F7FBFC] px-2 py-1.5 text-[#253237]" title={`Fit Score: ${score}/100`}>
      <span className="text-base font-black tabular-nums">{score}</span>
      <span className="ml-0.5 text-[10px] font-bold text-[#253237]/60">/100</span>
    </div>
  );
}

const MAX_REASON_LEN = 100;

export function LeadTableRow({ lead, onClick }: LeadTableRowProps) {
  const reason = lead.match_reason;
  const truncatedReason = reason && reason.length > MAX_REASON_LEN ? reason.slice(0, MAX_REASON_LEN) + "…" : reason;
  const hasEnrichmentWarning = lead.enrichment_status === "failed" || lead.enrichment_status === "partial";

  return (
    <tr
      className="group cursor-pointer border-b border-[#769FCD]/24 transition-colors hover:bg-[#769FCD]/12"
      onClick={() => onClick(lead)}
      tabIndex={0}
      onKeyDown={(e) => e.key === "Enter" && onClick(lead)}
      role="row"
    >
      <Cell className="w-10 text-center text-xs font-black text-[#253237]/60">#{lead.rank}</Cell>
      <Cell>
        <p className="max-w-[220px] truncate font-black leading-tight text-[#253237] transition-colors group-hover:text-[#769FCD]" title={lead.business_name}>{lead.business_name}</p>
      </Cell>
      <Cell className="max-w-[120px] text-xs font-semibold text-[#253237]/60">{lead.category ? <span className="block truncate" title={lead.category}>{lead.category}</span> : <Nil />}</Cell>
      <Cell className="max-w-[120px] font-semibold text-[#253237]/70">{lead.location ? <span className="block truncate" title={lead.location}>{lead.location}</span> : <Nil />}</Cell>
      <Cell className="font-semibold text-[#253237]/70">
        {lead.phone || lead.email || lead.website ? (
          <div className="space-y-1">
            {lead.phone && <a href={`tel:${lead.phone}`} className="block whitespace-nowrap hover:text-[#253237]" onClick={(e) => e.stopPropagation()}>{lead.phone}</a>}
            {lead.email && <a href={`mailto:${lead.email}`} className="block max-w-[190px] truncate hover:text-[#253237]" title={lead.email} onClick={(e) => e.stopPropagation()}>{lead.email}</a>}
            {lead.website && <ExternalLink url={lead.website} />}
          </div>
        ) : <Nil />}
      </Cell>
      <Cell><SourceBadges sources_found={lead.sources_found} source_type={lead.source_type} source_platform={lead.source_platform} /></Cell>
      <Cell className="text-center"><ScoreDisplay score={lead.fit_score} label={lead.label} /></Cell>
      <Cell><SourceConfidenceBadge source_confidence={lead.source_confidence} confidence_level={lead.confidence_level} compact /></Cell>
      <Cell><LabelBadge label={lead.label} /></Cell>
      <Cell className="max-w-[220px]">{truncatedReason ? <p className="text-xs leading-relaxed text-[#253237]/60" title={reason ?? ""}>{truncatedReason}</p> : <Nil />}</Cell>
      <Cell>
        <div className="flex items-center gap-2">
          <DataConflictIndicator data_conflicts={lead.data_conflicts} />
          {hasEnrichmentWarning && (
            <span title="Enrichment could not complete for this lead, but basic source data is still available." className="rounded-full border border-slate-300 bg-slate-50 px-2 py-1 text-xs font-black text-slate-700">
              {lead.enrichment_status}
            </span>
          )}
          {!hasEnrichmentWarning && (lead.data_conflicts?.length ?? 0) === 0 && <Nil />}
        </div>
      </Cell>
    </tr>
  );
}
