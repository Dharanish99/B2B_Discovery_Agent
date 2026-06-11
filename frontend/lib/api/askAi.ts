/**
 * API helpers for Phase 10 Ask AI and Report Summary endpoints.
 *
 * POST /api/v1/searches/{searchId}/ask
 * GET  /api/v1/searches/{searchId}/summary
 */

import { apiGet, apiPost } from "@/lib/api";
import type { AskAIResponse, ReportSummary } from "@/types/askAi";

/**
 * Submit a natural-language question about the current search results.
 * Returns a grounded answer from the AI (may take 5–15 seconds).
 */
export async function postAskAI(
  searchId: string,
  question: string
): Promise<AskAIResponse> {
  return apiPost<AskAIResponse>(`/api/v1/searches/${searchId}/ask`, { question });
}

/**
 * Fetch the AI-generated report summary for a completed search.
 * First call may be slow (generation). Subsequent calls are instant (cache).
 */
export async function fetchReportSummary(
  searchId: string
): Promise<ReportSummary> {
  return apiGet<ReportSummary>(`/api/v1/searches/${searchId}/summary`);
}
