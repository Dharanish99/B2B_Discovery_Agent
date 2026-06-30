/**
 * Search API helpers.
 *
 * Wraps apiPost / apiGet with typed request/response shapes for search operations.
 * All requests include the Supabase Bearer token via the shared api client.
 */

import { apiGet, apiPost } from "@/lib/api";
import type { ForumSummary } from "@/types/lead";

// ── Types ─────────────────────────────────────────────────────────────────────

export type SearchStatus = "queued" | "running" | "completed" | "failed";
export type SearchMode = "normal" | "deep" | "full_pipeline_test";
export type ProviderMode = "auto" | "all_enabled";

export interface SearchCreateRequest {
  business_profile_id: string;
  target_location?: string;
  desired_lead_count?: number;
  search_mode?: SearchMode;
  provider_mode?: ProviderMode;
  include_forum_signals?: boolean;
  include_startup_sources?: boolean;
}

export interface SearchCreateResponse {
  search_id: string;
  status: SearchStatus;
  created_at: string;
  search_mode: SearchMode;
  provider_mode: ProviderMode;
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
  search_mode?: SearchMode;
  provider_mode?: ProviderMode;
  detected_search_type?: string | null;
  selected_sources?: string[];
  skipped_sources?: Record<string, string>;
  source_router_decision?: Record<string, unknown> | null;
  forum_signals_count?: number | null;
  forum_market_summary?: string | null;
  forum_keywords?: string[] | null;
  forum_pain_points?: string[] | null;
}

export interface SearchTraceEvent {
  id: string;
  search_id: string;
  event_index: number;
  stage: string;
  event_type: string;
  status: string;
  severity: "debug" | "info" | "warning" | "error" | "critical";
  message: string;
  provider?: string | null;
  source_type?: string | null;
  duration_ms?: number | null;
  counts?: Record<string, unknown>;
  metadata?: Record<string, unknown>;
  error_code?: string | null;
  error_message?: string | null;
  created_at: string;
}

export interface SearchTraceResponse {
  search_id: string;
  summary: {
    search_type?: string | null;
    search_mode?: string | null;
    selected_sources?: string[];
    skipped_sources?: Array<{ source: string; reason: string }>;
    provider_results?: Record<string, Record<string, unknown>>;
    enrichment?: Record<string, unknown>;
    scoring?: Record<string, unknown>;
    main_warnings?: string[];
  };
  events: SearchTraceEvent[];
  total: number;
  limit: number;
  offset: number;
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

export async function fetchForumSummary(searchId: string): Promise<ForumSummary> {
  const response = await apiGet<ForumSummary>(`/api/v1/searches/${searchId}/forum-summary`);
  return {
    ...response,
    forum_keywords: Array.isArray(response.forum_keywords) ? response.forum_keywords : [],
    forum_pain_points: Array.isArray(response.forum_pain_points) ? response.forum_pain_points : [],
    high_intent_examples: Array.isArray(response.high_intent_examples) ? response.high_intent_examples : [],
    suggested_search_queries: Array.isArray(response.suggested_search_queries) ? response.suggested_search_queries : [],
  };
}

export async function fetchSearchTrace(searchId: string): Promise<SearchTraceResponse> {
  return apiGet<SearchTraceResponse>(`/api/v1/searches/${searchId}/trace?limit=120`);
}
