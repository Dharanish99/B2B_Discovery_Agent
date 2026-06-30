"use client";

import type { Lead, StartupEnrichment } from "@/types/lead";
import { SourceConfidenceBadge } from "./SourceConfidenceBadge";

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.map(String).filter(Boolean) : [];
}

function valueOrDash(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (Array.isArray(value)) return value.length ? value.join(", ") : "—";
  return String(value);
}

function hasStartupData(lead: Lead): boolean {
  const enrichment = lead.startup_enrichment;
  return Boolean(
    lead.startup_stage ||
    lead.startup_sector ||
    lead.startup_funding_status ||
    lead.startup_founded_year ||
    lead.dpiit_recognized !== null && lead.dpiit_recognized !== undefined ||
    (lead.startup_founders?.length ?? 0) > 0 ||
    (lead.startup_investors?.length ?? 0) > 0 ||
    (enrichment && Object.keys(enrichment).length > 0),
  );
}

export function StartupInfoPanel({ lead }: { lead: Lead }) {
  if (!hasStartupData(lead)) return null;

  const enrichment = (lead.startup_enrichment ?? {}) as StartupEnrichment;
  const founders = lead.startup_founders?.length ? lead.startup_founders : asStringArray(enrichment.founders);
  const investors = lead.startup_investors?.length ? lead.startup_investors : asStringArray(enrichment.investors);
  const profileUrl = enrichment.profile_url || enrichment.website || null;
  const dpiit = lead.dpiit_recognized ?? enrichment.dpiit_recognized;

  const rows: Array<[string, unknown]> = [
    ["Sector", lead.startup_sector ?? enrichment.sector],
    ["Stage", lead.startup_stage ?? enrichment.stage],
    ["Funding status", lead.startup_funding_status ?? enrichment.funding_status],
    ["Founders", founders],
    ["Investors", investors],
    ["Founded year", lead.startup_founded_year ?? enrichment.founded_year],
  ];

  if (dpiit !== undefined && dpiit !== null) {
    rows.push(["DPIIT", dpiit ? "Recognized" : "Not confirmed"]);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <SourceConfidenceBadge source_confidence={lead.startup_source_confidence} compact />
        {profileUrl && (
          <a href={profileUrl} target="_blank" rel="noopener noreferrer" className="chip-muted hover:text-[#253237]">
            Profile source
          </a>
        )}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {rows.map(([label, value]) => (
          <div key={label} className="rounded-2xl border border-[#769FCD]/28 bg-[#F7FBFC]/62 p-3">
            <p className="text-[11px] font-black uppercase tracking-[0.14em] text-[#253237]/45">{label}</p>
            <p className="mt-1 break-words text-sm font-semibold text-[#253237]/72">{valueOrDash(value)}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

export { hasStartupData };
