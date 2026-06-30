/**
 * TypeScript interfaces for lead result data.
 *
 * V2 intelligence fields are optional so older searches and older API responses
 * render safely.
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
  search_id?: string | null;
  rank: number;

  business_name: string;
  category: string | null;
  location: string | null;
  address: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;

  source_url: string | null;
  source_type: string | null;
  source_platform?: string | null;

  fit_score: number;
  label: LeadLabel;
  match_reason: string | null;
  suggested_action: string | null;

  confidence_level: string | null;  // "high" | "medium" | "low"
  source_confidence?: number | null;
  sources_found?: string[] | null;
  merged_from_raw_lead_ids?: string[] | null;
  data_conflicts?: DataConflict[] | null;
  enrichment_summary?: string | null;
  enrichment_status?: string | null;
  enrichment_errors?: unknown[] | Record<string, unknown> | string | null;
  enrichment_evidence?: EnrichmentEvidence | Record<string, unknown> | null;
  startup_enrichment?: StartupEnrichment | Record<string, unknown> | null;
  startup_source_confidence?: number | null;
  startup_stage?: string | null;
  startup_sector?: string | null;
  startup_funding_status?: string | null;
  startup_founders?: string[] | null;
  startup_investors?: string[] | null;
  startup_founded_year?: number | null;
  dpiit_recognized?: boolean | null;
  date_found: string | null;

  // Detail-only fields (present in LeadDetail, null in LeadSummary)
  description?: string | null;
  duplicate_group_id?: string | null;
  factor_breakdown?: Record<string, number> | null;
  services_offered?: string[] | null;
  social_links?: Record<string, string> | null;
  website_quality_score?: number | null;
}

export interface DataConflict {
  type?: string | null;
  severity?: "high" | "medium" | "low" | string | null;
  field?: string | null;
  values?: unknown[] | Record<string, unknown> | string | null;
  message?: string | null;
}

export interface EnrichmentEvidence {
  website_fetch?: Record<string, unknown> | null;
  website?: Record<string, unknown> | null;
  contact_extraction?: Record<string, unknown> | null;
  directory_evidence?: Record<string, unknown> | null;
  directory?: Record<string, unknown> | null;
  cross_source_validation?: Record<string, unknown> | null;
  [key: string]: unknown;
}

export interface StartupEnrichment {
  sector?: string | null;
  stage?: string | null;
  funding_status?: string | null;
  founders?: string[] | null;
  investors?: string[] | null;
  founded_year?: number | null;
  dpiit_recognized?: boolean | null;
  profile_url?: string | null;
  website?: string | null;
  [key: string]: unknown;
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
  forum_signals_count?: number | null;
  forum_market_summary?: string | null;
  forum_keywords?: string[] | null;
  forum_pain_points?: string[] | null;
}

export interface ForumSummary {
  search_id: string;
  forum_signals_count: number;
  forum_market_summary: string | null;
  forum_keywords: string[];
  forum_pain_points: string[];
  high_intent_examples: Array<{
    platform?: string | null;
    buying_intent_score?: number | null;
    excerpt?: string | null;
    pain_point?: string | null;
  }>;
  suggested_search_queries: string[];
}
