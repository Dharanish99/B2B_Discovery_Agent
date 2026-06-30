"use client";

import type { Lead } from "@/types/lead";
import { LabelBadge } from "./LabelBadge";
import { SourceBadges, getLeadSources } from "./SourceBadges";
import { SourceConfidenceBadge } from "./SourceConfidenceBadge";
import { EnrichmentSummaryPanel } from "./EnrichmentSummaryPanel";
import { StartupInfoPanel, hasStartupData } from "./StartupInfoPanel";

interface LeadDetailSheetProps {
  lead: Lead | null;
  loading?: boolean;
  onClose: () => void;
}

function Field({ label, value, href }: { label: string; value: string | null | undefined; href?: string }) {
  const display = value ?? "—";
  return (
    <div>
      <p className="mb-1 text-xs font-black uppercase tracking-[0.16em] text-[#253237]/60">{label}</p>
      {href && value ? (
        <a href={href} target="_blank" rel="noopener noreferrer" className="break-all text-sm font-bold text-[#253237] underline decoration-[#769FCD] underline-offset-4 hover:text-[#769FCD]">
          {display}
        </a>
      ) : (
        <p className="break-all text-sm font-semibold text-[#253237]/70">{display}</p>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-t border-[#769FCD]/35 pt-5 first:border-t-0 first:pt-0">
      <h3 className="mb-4 text-xs font-black uppercase tracking-[0.2em] text-[#253237]/60">{title}</h3>
      <div className="space-y-4">{children}</div>
    </section>
  );
}

function DisabledButton({ children, id }: { children: React.ReactNode; id: string }) {
  return (
    <div className="relative group">
      <button id={id} disabled className="w-full cursor-not-allowed rounded-2xl border border-[#769FCD]/35 bg-[#769FCD]/12 px-4 py-2.5 text-sm font-black text-[#253237]/60">
        {children}
      </button>
      <div className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-2 -translate-x-1/2 whitespace-nowrap rounded-full border border-[#769FCD]/35 bg-[#253237] px-3 py-1 text-xs font-bold text-[#F7FBFC] opacity-0 transition-opacity group-hover:opacity-100">
        Coming soon
      </div>
    </div>
  );
}

export function LeadDetailSheet({ lead, loading = false, onClose }: LeadDetailSheetProps) {
  if (!lead) return null;

  let sourceDomain = lead.source_url ?? null;
  try { sourceDomain = lead.source_url ? new URL(lead.source_url).hostname : null; } catch {}

  const CONFIDENCE_DISPLAY: Record<string, string> = { high: "High", medium: "Medium", low: "Low" };
  const confidenceDisplay = lead.confidence_level ? (CONFIDENCE_DISPLAY[lead.confidence_level] ?? lead.confidence_level) : null;

  const dateStr = lead.date_found ? new Date(lead.date_found).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : null;

  return (
    <>
      <div className="fixed inset-0 z-40 bg-[#253237]/50 backdrop-blur-sm" onClick={onClose} aria-hidden="true" />
      <div role="dialog" aria-modal="true" aria-label={`Lead detail: ${lead.business_name}`} className="fixed bottom-0 right-0 top-0 z-50 flex w-full max-w-xl flex-col border-l border-[#769FCD]/35 bg-[#F7FBFC] shadow-[0_0_90px_rgba(37,50,55,0.22)]">
        <div className="shrink-0 border-b border-[#769FCD]/35 p-6">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0 flex-1">
              <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/60">Lead detail</p>
              <h2 className="mt-2 truncate text-2xl font-black tracking-[-0.05em] text-[#253237]">{lead.business_name}</h2>
              {lead.category && <p className="mt-1 text-sm font-semibold text-[#253237]/60">{lead.category}</p>}
              <div className="mt-4 flex flex-wrap items-center gap-3">
                <LabelBadge label={lead.label} size="md" />
                <span className="rounded-full bg-[#253237] px-3 py-1 text-sm font-black text-[#F7FBFC]">{lead.fit_score}/100</span>
                <SourceConfidenceBadge source_confidence={lead.source_confidence} confidence_level={lead.confidence_level} />
                <SourceBadges sources_found={lead.sources_found} source_type={lead.source_type} source_platform={lead.source_platform} />
              </div>
            </div>
            <button id="close-lead-detail-sheet" onClick={onClose} className="shrink-0 rounded-full px-3 py-1.5 text-lg font-black text-[#253237]/60 hover:bg-[#769FCD]/18 hover:text-[#253237]" aria-label="Close">×</button>
          </div>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto p-6">
          {loading && (
            <div className="rounded-2xl border border-[#769FCD]/35 bg-[#769FCD]/12 p-3 text-sm font-bold text-[#253237]/62">
              Loading detailed evidence…
            </div>
          )}

          <Section title="Quick Contact">
            <div className="grid grid-cols-2 gap-4">
              <Field label="Phone" value={lead.phone} />
              <Field label="Email" value={lead.email} href={lead.email ? `mailto:${lead.email}` : undefined} />
            </div>
            <Field label="Website" value={lead.website} href={lead.website ?? undefined} />
            <Field label="Address" value={lead.address} />
            <Field label="Location" value={lead.location} />
            <Field label="Source URL" value={sourceDomain} href={lead.source_url ?? undefined} />
          </Section>

          <Section title="Why This Lead">
            {lead.match_reason ? (
              <div className="rounded-2xl bg-[#253237] p-4 text-[#F7FBFC]">
                <p className="text-sm leading-7 text-[#F7FBFC]/88">{lead.match_reason}</p>
              </div>
            ) : <p className="text-sm font-semibold text-[#253237]/60">No match analysis available.</p>}

            {lead.suggested_action && (
              <div className="rounded-2xl border border-[#769FCD]/35 bg-[#769FCD]/14 p-4">
                <p className="mb-1.5 text-xs font-black uppercase tracking-[0.18em] text-[#253237]/60">Suggested Action</p>
                <p className="text-sm font-semibold leading-7 text-[#253237]/70">{lead.suggested_action}</p>
              </div>
            )}
          </Section>

          <Section title="Source Intelligence">
            <div className="grid grid-cols-2 gap-4">
              <Field label="Source Type" value={lead.source_type} />
              <Field label="Source Platform" value={lead.source_platform} />
              <Field label="Legacy Confidence" value={confidenceDisplay} />
              <Field label="Merged Sources" value={String(getLeadSources(lead.sources_found, lead.source_type, lead.source_platform).length || "—")} />
            </div>
            <div>
              <p className="mb-2 text-xs font-black uppercase tracking-[0.16em] text-[#253237]/60">Sources Found</p>
              <SourceBadges sources_found={lead.sources_found} source_type={lead.source_type} source_platform={lead.source_platform} maxVisible={8} />
            </div>
            <Field label="Date Found" value={dateStr} />
          </Section>

          <Section title="Enrichment">
            <EnrichmentSummaryPanel lead={lead} />
          </Section>

          {hasStartupData(lead) && (
            <Section title="Startup Intelligence">
              <StartupInfoPanel lead={lead} />
            </Section>
          )}

          {lead.description && (
            <Section title="Business Description">
              <p className="text-sm leading-7 text-[#253237]/70">{lead.description}</p>
            </Section>
          )}

          {lead.factor_breakdown && Object.keys(lead.factor_breakdown).length > 0 && (
            <Section title="Score Breakdown">
              <div className="space-y-3">
                {Object.entries(lead.factor_breakdown).map(([key, val]) => {
                  const label = key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
                  const pct = Math.round((val / 20) * 100);
                  return (
                    <div key={key} className="grid grid-cols-[10rem_1fr_2rem] items-center gap-3">
                      <span className="text-xs font-bold text-[#253237]/60">{label}</span>
                      <div className="h-2 rounded-full bg-[#769FCD]/20">
                        <div className="h-2 rounded-full bg-[#253237] transition-all" style={{ width: `${Math.min(pct, 100)}%` }} />
                      </div>
                      <span className="text-right text-xs font-black tabular-nums text-[#253237]/70">{Number(val).toFixed(1)}</span>
                    </div>
                  );
                })}
              </div>
            </Section>
          )}
        </div>

        <div className="shrink-0 space-y-3 border-t border-[#769FCD]/35 bg-[#F7FBFC] p-6">
          <div className="grid grid-cols-2 gap-3">
            <DisabledButton id="research-lead-button">Research Lead</DisabledButton>
            <DisabledButton id="outreach-draft-button">Outreach Draft</DisabledButton>
          </div>
          <button onClick={onClose} className="btn-secondary w-full px-5 py-3 text-sm">Close</button>
        </div>
      </div>
    </>
  );
}
