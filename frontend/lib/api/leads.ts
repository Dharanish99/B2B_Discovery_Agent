/**
 * Lead API client functions (Phase 9).
 *
 * Wraps apiGet with typed requests/responses for lead operations.
 * Uses the shared api client which injects the Supabase Bearer token.
 */

import { apiGet } from "@/lib/api";
import type { DataConflict, Lead, LeadsListResponse } from "@/types/lead";

// ── Types ─────────────────────────────────────────────────────────────────────

export interface FetchLeadsParams {
  limit?: number;
  offset?: number;
  label?: string;
}

// ── API helpers ───────────────────────────────────────────────────────────────

function asArray<T = unknown>(value: unknown): T[] {
  if (Array.isArray(value)) return value as T[];
  if (typeof value === "string") {
    try {
      const parsed = JSON.parse(value);
      return Array.isArray(parsed) ? parsed as T[] : [];
    } catch {
      return value.trim() ? [value as T] : [];
    }
  }
  return [];
}

function normalizeLead(lead: Lead): Lead {
  return {
    ...lead,
    source_url: lead.source_url ?? null,
    sources_found: asArray<string>(lead.sources_found),
    merged_from_raw_lead_ids: asArray<string>(lead.merged_from_raw_lead_ids),
    data_conflicts: asArray<DataConflict>(lead.data_conflicts),
    startup_founders: asArray<string>(lead.startup_founders),
    startup_investors: asArray<string>(lead.startup_investors),
  };
}

export async function fetchLeads(
  searchId: string,
  params?: FetchLeadsParams
): Promise<LeadsListResponse> {
  const qs = new URLSearchParams();
  if (params?.limit !== undefined) qs.set("limit", String(params.limit));
  if (params?.offset !== undefined) qs.set("offset", String(params.offset));
  if (params?.label) qs.set("label", params.label);

  const query = qs.toString() ? `?${qs.toString()}` : "";
  const response = await apiGet<LeadsListResponse>(`/api/v1/searches/${searchId}/leads${query}`);
  return {
    ...response,
    leads: (response.leads ?? []).map(normalizeLead),
  };
}

export async function fetchLeadDetail(leadId: string): Promise<Lead> {
  const lead = await apiGet<Lead>(`/api/v1/leads/${leadId}`);
  return normalizeLead(lead);
}
