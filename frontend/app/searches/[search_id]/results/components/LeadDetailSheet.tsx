"use client";

import { useState } from "react";
import type { Lead } from "@/types/lead";
import { LabelBadge } from "./LabelBadge";
import { ScoreBadge } from "./ScoreBadge";

interface LeadDetailSheetProps {
  lead: Lead | null;
  onClose: () => void;
}

function Field({ label, value, href }: { label: string; value: string | null | undefined; href?: string }) {
  const display = value ?? "—";
  return (
    <div>
      <p className="text-xs font-medium text-slate-500 uppercase tracking-wide mb-1">{label}</p>
      {href && value ? (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          className="text-violet-400 hover:text-violet-300 text-sm break-all underline underline-offset-2 transition-colors"
        >
          {display}
        </a>
      ) : (
        <p className="text-white text-sm break-all">{display}</p>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="border-t border-slate-800/60 pt-5 mt-5 first:border-t-0 first:pt-0 first:mt-0">
      <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-4">{title}</h3>
      <div className="space-y-4">{children}</div>
    </div>
  );
}

function DisabledButton({ children, id }: { children: React.ReactNode; id: string }) {
  return (
    <div className="relative group">
      <button
        id={id}
        disabled
        className="w-full py-2.5 px-4 rounded-xl border border-slate-700 text-slate-500 text-sm font-medium cursor-not-allowed bg-slate-900/40 flex items-center justify-center gap-2"
      >
        {children}
      </button>
      <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-2 py-1 bg-slate-800 text-slate-300 text-xs rounded-lg opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none whitespace-nowrap z-10 border border-slate-700">
        Coming soon
      </div>
    </div>
  );
}

export function LeadDetailSheet({ lead, onClose }: LeadDetailSheetProps) {
  if (!lead) return null;

  // Extract domain from source URL
  let sourceDomain = lead.source_url;
  try {
    sourceDomain = new URL(lead.source_url).hostname;
  } catch {
    // keep raw url
  }

  const CONFIDENCE_DISPLAY: Record<string, string> = { high: "High", medium: "Medium", low: "Low" };
  const confidenceDisplay = lead.confidence_level
    ? (CONFIDENCE_DISPLAY[lead.confidence_level] ?? lead.confidence_level)
    : null;

  const dateStr = lead.date_found
    ? new Date(lead.date_found).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })
    : null;

  return (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-sm z-40 transition-opacity"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Sheet */}
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Lead detail: ${lead.business_name}`}
        className="fixed right-0 top-0 bottom-0 w-full max-w-lg z-50 bg-slate-950 border-l border-slate-800/60 shadow-2xl flex flex-col"
      >
        {/* Header */}
        <div className="flex items-start justify-between p-6 border-b border-slate-800/60 shrink-0">
          <div className="flex-1 min-w-0 mr-4">
            <h2 className="text-white font-bold text-lg leading-tight truncate">{lead.business_name}</h2>
            {lead.category && (
              <p className="text-slate-400 text-sm mt-0.5">{lead.category}</p>
            )}
            <div className="flex items-center gap-3 mt-3">
              <LabelBadge label={lead.label} size="md" />
              <span className="text-slate-500 text-xs font-medium">Fit Score</span>
              <span className="text-white font-bold text-lg">{lead.fit_score}<span className="text-slate-500 text-sm font-normal">/100</span></span>
            </div>
          </div>
          <button
            id="close-lead-detail-sheet"
            onClick={onClose}
            className="shrink-0 w-8 h-8 flex items-center justify-center rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
            aria-label="Close"
          >
            <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Scrollable body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-0">

          {/* Contact */}
          <Section title="Contact Information">
            <div className="grid grid-cols-2 gap-4">
              <Field label="Phone" value={lead.phone} />
              <Field label="Email" value={lead.email} href={lead.email ? `mailto:${lead.email}` : undefined} />
            </div>
            <Field label="Website" value={lead.website} href={lead.website ?? undefined} />
            <Field label="Address" value={lead.address} />
            <Field label="Location" value={lead.location} />
          </Section>

          {/* Discovery */}
          <Section title="Discovery Details">
            <div className="grid grid-cols-2 gap-4">
              <Field label="Source Type" value={lead.source_type} />
              <Field label="Confidence" value={confidenceDisplay} />
            </div>
            <Field label="Source URL" value={sourceDomain} href={lead.source_url} />
            <Field label="Date Found" value={dateStr} />
          </Section>

          {/* Match section */}
          <Section title="Match Analysis">
            {lead.match_reason ? (
              <div className="bg-violet-500/10 border border-violet-500/20 rounded-xl p-4">
                <p className="text-violet-200 text-sm leading-relaxed">{lead.match_reason}</p>
              </div>
            ) : (
              <p className="text-slate-500 text-sm">No match analysis available.</p>
            )}

            {lead.suggested_action && (
              <div className="bg-emerald-500/10 border border-emerald-500/20 rounded-xl p-4">
                <p className="text-xs font-semibold text-emerald-400 uppercase tracking-wide mb-1.5">Suggested Action</p>
                <p className="text-emerald-200 text-sm leading-relaxed">{lead.suggested_action}</p>
              </div>
            )}
          </Section>

          {/* Description */}
          {lead.description && (
            <Section title="Business Description">
              <p className="text-slate-300 text-sm leading-relaxed">{lead.description}</p>
            </Section>
          )}

          {/* Factor Breakdown */}
          {lead.factor_breakdown && Object.keys(lead.factor_breakdown).length > 0 && (
            <Section title="Score Breakdown">
              <div className="space-y-2">
                {Object.entries(lead.factor_breakdown).map(([key, val]) => {
                  const label = key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
                  const pct = Math.round((val / 20) * 100); // assuming max 20 per factor
                  return (
                    <div key={key} className="flex items-center gap-3">
                      <span className="text-slate-400 text-xs w-40 shrink-0">{label}</span>
                      <div className="flex-1 bg-slate-800 rounded-full h-1.5">
                        <div
                          className="bg-violet-500 h-1.5 rounded-full transition-all"
                          style={{ width: `${Math.min(pct, 100)}%` }}
                        />
                      </div>
                      <span className="text-slate-300 text-xs w-8 text-right tabular-nums">{Number(val).toFixed(1)}</span>
                    </div>
                  );
                })}
              </div>
            </Section>
          )}
        </div>

        {/* Footer actions */}
        <div className="p-6 border-t border-slate-800/60 space-y-3 shrink-0 bg-slate-950">
          <div className="grid grid-cols-2 gap-3">
            <DisabledButton id="research-lead-button">
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
              </svg>
              Research Lead
            </DisabledButton>
            <DisabledButton id="outreach-draft-button">
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
              </svg>
              Outreach Draft
            </DisabledButton>
          </div>
          <button
            onClick={onClose}
            className="w-full py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-sm font-medium transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </>
  );
}
