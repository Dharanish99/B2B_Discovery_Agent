"use client";

import type { Lead } from "@/types/lead";
import { LabelBadge } from "./LabelBadge";
import { ScoreBadge } from "./ScoreBadge";

interface LeadTableRowProps {
  lead: Lead;
  onClick: (lead: Lead) => void;
}

function Cell({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return (
    <td className={`px-4 py-3.5 text-sm ${className}`}>{children}</td>
  );
}

/** Em-dash placeholder for null / empty fields — never blank, never "null". */
function Nil() {
  return <span className="text-slate-600 select-none">—</span>;
}

function ExternalLink({ url }: { url: string }) {
  let domain = url;
  try {
    domain = new URL(url).hostname;
  } catch {
    // keep raw
  }
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="text-blue-400 hover:text-blue-300 underline underline-offset-2 transition-colors max-w-[140px] truncate block"
      onClick={(e) => e.stopPropagation()}
      title={url}
    >
      {domain}
    </a>
  );
}

/** Score colour coding matching the Excel export spec. */
function ScoreDisplay({ score, label }: { score: number; label: string }) {
  const colourClass =
    score >= 85 ? "text-rose-500 font-bold" :
    score >= 70 ? "text-amber-500 font-bold" :
    score >= 50 ? "text-slate-400 font-medium" :
                  "text-slate-600 font-medium";

  return (
    <span className={`text-base tabular-nums ${colourClass}`} title={`Fit Score: ${score}/100`}>
      {score}
      <span className="text-[10px] opacity-60 ml-0.5">/100</span>
    </span>
  );
}

const MAX_REASON_LEN      = 100;
const MAX_ACTION_LEN      = 60;

export function LeadTableRow({ lead, onClick }: LeadTableRowProps) {
  const reason           = lead.match_reason;
  const truncatedReason  = reason && reason.length > MAX_REASON_LEN
    ? reason.slice(0, MAX_REASON_LEN) + "…"
    : reason;

  const action           = lead.suggested_action;
  const truncatedAction  = action && action.length > MAX_ACTION_LEN
    ? action.slice(0, MAX_ACTION_LEN) + "…"
    : action;

  return (
    <tr
      className="border-b border-slate-800/40 hover:bg-slate-800/30 cursor-pointer transition-colors group"
      onClick={() => onClick(lead)}
      tabIndex={0}
      onKeyDown={(e) => e.key === "Enter" && onClick(lead)}
      role="row"
    >
      {/* 1. Rank */}
      <Cell className="text-slate-500 font-mono text-xs w-10 text-center">
        #{lead.rank}
      </Cell>

      {/* 2. Business Name */}
      <Cell>
        <p className="text-white font-semibold leading-tight group-hover:text-violet-300 transition-colors max-w-[200px] truncate" title={lead.business_name}>
          {lead.business_name}
        </p>
      </Cell>

      {/* 3. Category */}
      <Cell className="text-slate-400 text-xs max-w-[120px]">
        {lead.category
          ? <span className="truncate block" title={lead.category}>{lead.category}</span>
          : <Nil />}
      </Cell>

      {/* 4. Location */}
      <Cell className="text-slate-300 max-w-[120px]">
        {lead.location
          ? <span className="truncate block" title={lead.location}>{lead.location}</span>
          : <Nil />}
      </Cell>

      {/* 5. Phone */}
      <Cell className="text-slate-300">
        {lead.phone
          ? <a href={`tel:${lead.phone}`} className="hover:text-white transition-colors whitespace-nowrap" onClick={(e) => e.stopPropagation()}>{lead.phone}</a>
          : <Nil />}
      </Cell>

      {/* 6. Email */}
      <Cell className="text-slate-300">
        {lead.email
          ? <a href={`mailto:${lead.email}`} className="hover:text-white transition-colors truncate block max-w-[160px]" title={lead.email} onClick={(e) => e.stopPropagation()}>{lead.email}</a>
          : <Nil />}
      </Cell>

      {/* 7. Website — domain only, opens in new tab */}
      <Cell>
        {lead.website ? <ExternalLink url={lead.website} /> : <Nil />}
      </Cell>

      {/* 8. Fit Score — colour coded */}
      <Cell className="text-center">
        <ScoreDisplay score={lead.fit_score} label={lead.label} />
      </Cell>

      {/* 9. Lead Quality (label badge) */}
      <Cell>
        <LabelBadge label={lead.label} />
      </Cell>

      {/* 10. Why This Lead — truncated to 100 chars, full text on hover tooltip */}
      <Cell className="max-w-[220px]">
        {truncatedReason ? (
          <p className="text-slate-400 text-xs leading-relaxed" title={reason ?? ""}>
            {truncatedReason}
          </p>
        ) : <Nil />}
      </Cell>

      {/* 11. Recommended Action — truncated to 60 chars */}
      <Cell className="max-w-[180px]">
        {truncatedAction ? (
          <p className="text-slate-500 text-xs leading-relaxed" title={action ?? ""}>
            {truncatedAction}
          </p>
        ) : <Nil />}
      </Cell>
    </tr>
  );
}
