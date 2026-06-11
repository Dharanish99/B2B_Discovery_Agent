/**
 * Search API helpers.
 *
 * Wraps apiPost / apiGet with typed request/response shapes for search operations.
 * All requests include the Supabase Bearer token via the shared api client.
 */

import { apiGet, apiPost } from "@/lib/api";

// ── Types ─────────────────────────────────────────────────────────────────────

export type SearchStatus = "queued" | "running" | "completed" | "failed";

export interface SearchCreateRequest {
  business_profile_id: string;
  target_location?: string;
  desired_lead_count?: number;
}

export interface SearchCreateResponse {
  search_id: string;
  status: SearchStatus;
  created_at: string;
}

export interface SearchStatusResponse {
  search_id: string;
  status: SearchStatus;
  current_stage: string | null;
  raw_leads_found: number;
  qualified_leads: number;
  duplicates_removed: number;
  hot_leads_count: number;
  warm_leads_count: number;
  failure_reason: string | null;
  queried_at: string | null;
  completed_at: string | null;
  generated_queries: string[] | null;
}

// ── API helpers ───────────────────────────────────────────────────────────────

export async function createSearch(
  payload: SearchCreateRequest
): Promise<SearchCreateResponse> {
  return apiPost<SearchCreateResponse>("/api/v1/searches/", payload);
}

export async function fetchSearchStatus(
  searchId: string
): Promise<SearchStatusResponse> {
  return apiGet<SearchStatusResponse>(`/api/v1/searches/${searchId}/status`);
}
