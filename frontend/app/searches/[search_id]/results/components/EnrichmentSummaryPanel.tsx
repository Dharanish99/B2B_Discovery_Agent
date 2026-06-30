"use client";

import type { EnrichmentEvidence, Lead } from "@/types/lead";
import { DataConflictIndicator } from "./DataConflictIndicator";

function valueText(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") return String(value);
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return value.length ? value.map(valueText).join(", ") : "—";
  return "Available";
}

function pick(evidence: EnrichmentEvidence | Record<string, unknown> | null | undefined, keys: string[]): Record<string, unknown> | null {
  if (!evidence || typeof evidence !== "object") return null;
  for (const key of keys) {
    const value = evidence[key];
    if (value && typeof value === "object" && !Array.isArray(value)) return value as Record<string, unknown>;
  }
  return null;
}

function EvidenceRows({ rows }: { rows: Array<[string, unknown]> }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {rows.map(([label, value]) => (
        <div key={label} className="rounded-2xl border border-[#769FCD]/28 bg-[#F7FBFC]/62 p-3">
          <p className="text-[11px] font-black uppercase tracking-[0.14em] text-[#253237]/45">{label}</p>
          <p className="mt-1 break-words text-sm font-semibold text-[#253237]/72">{valueText(value)}</p>
        </div>
      ))}
    </div>
  );
}

export function EnrichmentSummaryPanel({ lead }: { lead: Lead }) {
  const evidence = lead.enrichment_evidence;
  const website = pick(evidence, ["website_fetch", "website", "website_analysis"]);
  const directory = pick(evidence, ["directory_evidence", "directory", "directories"]);
  const contact = pick(evidence, ["contact_extraction", "contacts", "contact_evidence"]);

  return (
    <div className="space-y-4">
      <EvidenceRows
        rows={[
          ["Status", lead.enrichment_status || "—"],
          ["Summary", lead.enrichment_summary || "—"],
        ]}
      />

      <div>
        <p className="mb-2 text-xs font-black uppercase tracking-[0.18em] text-[#253237]/50">Website Analysis</p>
        <EvidenceRows
          rows={[
            ["Homepage fetched", website?.success ?? website?.homepage_fetched],
            ["Contact page", website?.contact_page_found ?? website?.has_contact_page],
            ["Services/About page", website?.services_page_found ?? website?.about_page_found],
            ["Fetcher", website?.fetcher_used ?? website?.strategy],
          ]}
        />
      </div>

      <div>
        <p className="mb-2 text-xs font-black uppercase tracking-[0.18em] text-[#253237]/50">Directory Evidence</p>
        <EvidenceRows
          rows={[
            ["JustDial", directory?.justdial],
            ["IndiaMART", directory?.indiamart],
            ["Startup sources", directory?.tracxn ?? directory?.startup_india],
            ["Cross-source", directory?.cross_source_validation],
          ]}
        />
      </div>

      <div>
        <p className="mb-2 text-xs font-black uppercase tracking-[0.18em] text-[#253237]/50">Contact Evidence</p>
        <EvidenceRows
          rows={[
            ["Phone found", contact?.phone_found ?? Boolean(lead.phone)],
            ["Email found", contact?.email_found ?? Boolean(lead.email)],
            ["Website contact", contact?.contact_page_url],
            ["Errors", lead.enrichment_errors ? "Review needed" : "—"],
          ]}
        />
      </div>

      <div>
        <p className="mb-2 text-xs font-black uppercase tracking-[0.18em] text-[#253237]/50">Conflicts / Warnings</p>
        <DataConflictIndicator data_conflicts={lead.data_conflicts} variant="detail" />
      </div>

      {process.env.NODE_ENV === "development" && evidence && (
        <details className="rounded-2xl border border-[#769FCD]/28 bg-[#F7FBFC]/70 p-3">
          <summary className="cursor-pointer text-xs font-black uppercase tracking-[0.16em] text-[#253237]/55">View technical evidence</summary>
          <pre className="mt-3 max-h-64 overflow-auto whitespace-pre-wrap text-xs text-[#253237]/65">{JSON.stringify(evidence, null, 2)}</pre>
        </details>
      )}
    </div>
  );
}
