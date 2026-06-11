/**
 * Lead API client functions (Phase 9).
 *
 * Wraps apiGet with typed requests/responses for lead operations.
 * Uses the shared api client which injects the Supabase Bearer token.
 */

import { apiGet } from "@/lib/api";
import type { Lead, LeadsListResponse } from "@/types/lead";

// ── Types ─────────────────────────────────────────────────────────────────────

export interface FetchLeadsParams {
  limit?: number;
  offset?: number;
  label?: string;
}

// ── API helpers ───────────────────────────────────────────────────────────────

export async function fetchLeads(
  searchId: string,
  params?: FetchLeadsParams
): Promise<LeadsListResponse> {
  const qs = new URLSearchParams();
  if (params?.limit !== undefined) qs.set("limit", String(params.limit));
  if (params?.offset !== undefined) qs.set("offset", String(params.offset));
  if (params?.label) qs.set("label", params.label);

  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiGet<LeadsListResponse>(`/api/v1/searches/${searchId}/leads${query}`);
}

export async function fetchLeadDetail(leadId: string): Promise<Lead> {
  return apiGet<Lead>(`/api/v1/leads/${leadId}`);
}
