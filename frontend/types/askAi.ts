/**
 * TypeScript types for Phase 10 Ask AI and Report Summary features.
 */

export interface AskAIRequest {
  question: string;
}

export interface AskAIResponse {
  answer: string;
  search_id: string;
  interaction_id: string;
}

export interface ReportSummary {
  search_id: string;
  summary: string;
  generated: boolean;   // true = freshly generated, false = from cache
}

/** In-memory Q&A exchange tracked within a browser session (not persisted). */
export interface QAExchange {
  question: string;
  answer: string;
  timestamp: Date;
}
