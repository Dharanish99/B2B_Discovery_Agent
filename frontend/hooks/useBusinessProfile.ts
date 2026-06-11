"use client";

/**
 * useBusinessProfile hook — create and fetch business profiles.
 *
 * Wraps apiPost / apiGet / apiPatch with TypeScript types for the business profile API.
 */

import { apiGet, apiPatch, apiPost } from "@/lib/api";

// ── Types ─────────────────────────────────────────────────────────────────────

export interface AIProfileOutput {
  business_type: string;
  services_offered: string[];
  target_customer_types: string[];
  target_industries: string[];
  target_location: string;
  suggested_keywords: string[];
  excluded_keywords: string[];
  ideal_client_summary: string;
  enrichment_applied?: boolean;
}

export interface EnrichmentSuggestions {
  added_industries: string[];
  added_keywords:   string[];
  added_exclusions: string[];
}

export interface BusinessProfileResponse {
  id: string;
  user_id: string;
  business_name: string;
  business_description: string | null;
  services: string[] | null;
  target_client_types: string[] | null;
  target_industries: string[] | null;
  target_location: string;
  suggested_keywords: string[] | null;
  excluded_keywords: string[] | null;
  ai_profile_json: AIProfileOutput | null;
  ideal_client_summary: string | null;
  market_insight: string | null;
  created_at: string;
  // Only present in POST response (not stored in DB)
  enrichment_suggestions: EnrichmentSuggestions | null;
}

export interface BusinessProfileFormData {
  business_name: string;
  business_description: string;
  services: string[];
  target_client_types: string[];
  target_industries: string[];
  target_location: string;
  excluded_keywords: string[];
  desired_lead_count: number;
}

export interface ProfilePatchBody {
  target_industries?:  string[];
  suggested_keywords?: string[];
  excluded_keywords?:  string[];
}

// ── Hook ──────────────────────────────────────────────────────────────────────

export function useBusinessProfile() {
  async function createProfile(
    data: BusinessProfileFormData
  ): Promise<BusinessProfileResponse> {
    return apiPost<BusinessProfileResponse>("/api/v1/business-profiles/", data);
  }

  async function getProfile(id: string): Promise<BusinessProfileResponse> {
    return apiGet<BusinessProfileResponse>(`/api/v1/business-profiles/${id}`);
  }

  async function listProfiles(): Promise<BusinessProfileResponse[]> {
    return apiGet<BusinessProfileResponse[]>("/api/v1/business-profiles/");
  }

  async function patchProfile(
    id: string,
    body: ProfilePatchBody,
  ): Promise<BusinessProfileResponse> {
    return apiPatch<BusinessProfileResponse>(`/api/v1/business-profiles/${id}`, body);
  }

  return { createProfile, getProfile, listProfiles, patchProfile };
}
