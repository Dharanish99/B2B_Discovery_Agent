/**
 * Profiles API — client-side helpers for profile management.
 *
 * patchProfileArrays: calls PATCH /api/v1/business-profiles/{id}
 * to update target_industries, suggested_keywords, or excluded_keywords.
 * All three are optional — only the provided keys are updated.
 */

import { apiPatch } from "@/lib/api";

export interface ProfilePatchBody {
  target_industries?:  string[];
  suggested_keywords?: string[];
  excluded_keywords?:  string[];
}

export async function patchProfileArrays(
  profileId: string,
  body: ProfilePatchBody,
): Promise<void> {
  await apiPatch<unknown>(`/api/v1/business-profiles/${profileId}`, body);
}
