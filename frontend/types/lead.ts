/**
 * TypeScript interfaces for lead result data (Phase 9).
 *
 * Mirrors the Pydantic schemas in backend/schemas/lead_schemas.py.
 * Optional fields may be null (never undefined) — the backend always emits the key.
 */

/** Raw label values stored in the database. */
export type LeadLabel = "hot" | "warm" | "low_priority" | "not_relevant";

/** Maps DB label values to human-readable display strings. */
export const LABEL_DISPLAY: Record<LeadLabel, string> = {
  hot:          "Hot Lead",
  warm:         "Warm Lead",
  low_priority: "Low Priority",
  not_relevant: "Not Relevant",
};

export interface Lead {
  id: string;
  rank: number;

  business_name: string;
  category: string | null;
  location: string | null;
  address: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;

  source_url: string;
  source_type: string | null;

  fit_score: number;
  label: LeadLabel;
  match_reason: string | null;
  suggested_action: string | null;

  confidence_level: string | null;  // "high" | "medium" | "low"
  date_found: string | null;

  // Detail-only fields (present in LeadDetail, null in LeadSummary)
  description?: string | null;
  duplicate_group_id?: string | null;
  factor_breakdown?: Record<string, number> | null;
  services_offered?: string[] | null;
  social_links?: Record<string, string> | null;
  website_quality_score?: number | null;
}

export interface LeadsListResponse {
  search_id: string;
  total: number;
  returned: number;
  offset: number;
  leads: Lead[];
}

export interface SearchSummary {
  search_id: string;
  status: "queued" | "running" | "completed" | "failed";
  current_stage: string | null;
  raw_leads_found: number;
  qualified_leads: number;
  duplicates_removed: number;
  hot_leads_count: number;
  warm_leads_count: number;
  failure_reason: string | null;
  completed_at: string | null;
}
