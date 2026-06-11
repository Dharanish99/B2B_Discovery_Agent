"use client";

import { useEffect, useState, useCallback, useRef } from "react";
import { useParams, useRouter } from "next/navigation";
import { fetchSearchStatus } from "@/lib/api/searches";
import { fetchLeads } from "@/lib/api/leads";
import { fetchReportSummary } from "@/lib/api/askAi";
import { supabase } from "@/lib/supabase";
import type { Lead } from "@/types/lead";
import type { SearchStatusResponse } from "@/lib/api/searches";
import { SummaryCards } from "./components/SummaryCards";
import { LeadTable } from "./components/LeadTable";
import { LeadDetailSheet } from "./components/LeadDetailSheet";
import { ReportSummaryCard } from "./components/ReportSummaryCard";
import { AskAIPanel } from "./components/AskAIPanel";
import { ExportButton } from "./components/ExportButton";

// ── Disabled placeholder button ────────────────────────────────────────────────

function ComingSoonButton({ id, children }: { id: string; children: React.ReactNode }) {
  return (
    <div className="relative group">
      <button
        id={id}
        disabled
        className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-700 text-slate-500 text-sm font-medium cursor-not-allowed bg-slate-900/60"
      >
        {children}
      </button>
      <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-2 py-1 bg-slate-800 text-slate-300 text-xs rounded-lg opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none whitespace-nowrap z-10 border border-slate-700">
        Coming soon
      </div>
    </div>
  );
}

// ── Error state ────────────────────────────────────────────────────────────────

function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-950 via-slate-900 to-slate-950 flex items-center justify-center p-6">
      <div className="bg-red-500/10 border border-red-500/30 rounded-2xl p-8 max-w-md w-full text-center space-y-4">
        <div className="w-12 h-12 mx-auto rounded-2xl bg-red-500/20 flex items-center justify-center">
          <svg className="w-6 h-6 text-red-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.962-.833-2.732 0L4.072 16.5c-.77.833.193 2.5 1.732 2.5z" />
          </svg>
        </div>
        <p className="text-red-300 font-medium">{message}</p>
        <button
          id="retry-results-button"
          onClick={onRetry}
          className="w-full py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-sm font-medium transition-colors"
        >
          Retry
        </button>
      </div>
    </div>
  );
}

// ── Main page ──────────────────────────────────────────────────────────────────

export default function ResultsPage() {
  const params   = useParams();
  const router   = useRouter();
  const searchId = params.search_id as string;

  const [search,  setSearch]  = useState<SearchStatusResponse | null>(null);
  const [leads,   setLeads]   = useState<Lead[]>([]);
  const [selectedLead, setSelectedLead] = useState<Lead | null>(null);
  const [loadingSearch, setLoadingSearch] = useState(true);
  const [loadingLeads,  setLoadingLeads]  = useState(true);
  const [error,   setError]   = useState<string | null>(null);

  // AI features
  const [summary,        setSummary]        = useState<string | null>(null);
  const [loadingSummary, setLoadingSummary] = useState(true);
  const [askAiOpen,      setAskAiOpen]      = useState(false);
  const askAiRef = useRef<HTMLDivElement>(null);

  // ── Fetch search summary ───────────────────────────────────────────────────

  const loadSearch = useCallback(async () => {
    try {
      const data = await fetchSearchStatus(searchId);
      setSearch(data);
      if (data.status !== "completed") {
        router.replace(`/searches/${searchId}/progress`);
        return;
      }
      setLoadingSearch(false);
    } catch (err: unknown) {
      if (err instanceof Error && err.message === "UNAUTHORIZED") {
        router.replace("/login");
        return;
      }
      const msg = err instanceof Error ? err.message : "Unknown error";
      setError(`Failed to load search: ${msg}`);
      setLoadingSearch(false);
    }
  }, [searchId, router]);

  // ── Fetch leads ────────────────────────────────────────────────────────────

  const loadLeads = useCallback(async () => {
    try {
      setLoadingLeads(true);
      const data = await fetchLeads(searchId, { limit: 200 });
      setLeads(data.leads);
      setLoadingLeads(false);
    } catch (err: unknown) {
      if (err instanceof Error && err.message === "UNAUTHORIZED") {
        router.replace("/login");
        return;
      }
      const msg = err instanceof Error ? err.message : "Unknown error";
      setError(`Failed to load leads: ${msg}`);
      setLoadingLeads(false);
    }
  }, [searchId, router]);

  // ── Fetch AI report summary ────────────────────────────────────────────────

  const loadSummary = useCallback(async () => {
    try {
      setLoadingSummary(true);
      const data = await fetchReportSummary(searchId);
      setSummary(data.summary);
    } catch (_err) {
      // Summary failure is non-blocking — show fallback via null
      setSummary(null);
    } finally {
      setLoadingSummary(false);
    }
  }, [searchId]);

  useEffect(() => {
    if (!searchId) return;
    loadSearch().then(() => {
      loadLeads();
      loadSummary();
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchId]);

  // ── Toggle Ask AI panel ────────────────────────────────────────────────────

  function handleAskAIToggle() {
    setAskAiOpen((prev) => !prev);
    if (!askAiOpen && askAiRef.current) {
      setTimeout(() => {
        askAiRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 50);
    }
  }

  // ── Sign out ───────────────────────────────────────────────────────────────

  async function handleSignOut() {
    await supabase.auth.signOut();
    router.replace("/login");
  }

  // ── Error state ────────────────────────────────────────────────────────────

  if (error) {
    return (
      <ErrorState
        message={error}
        onRetry={() => {
          setError(null);
          loadSearch().then(() => { loadLeads(); loadSummary(); });
        }}
      />
    );
  }

  // ── Derived counts ─────────────────────────────────────────────────────────

  const hotCount  = search?.hot_leads_count  ?? 0;
  const warmCount = search?.warm_leads_count ?? 0;
  const qualCount = search?.qualified_leads  ?? 0;
  const notRelevantCount = leads.filter((l) => l.label === "not_relevant").length;
  const lowPriorityCount = Math.max(0, qualCount - hotCount - warmCount - notRelevantCount);

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-950 via-slate-900 to-slate-950">

      {/* Header */}
      <header className="border-b border-slate-800/60 bg-slate-950/80 backdrop-blur-xl sticky top-0 z-30">
        <div className="max-w-[1400px] mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-violet-600 flex items-center justify-center shrink-0">
              <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
              </svg>
            </div>
            <div className="min-w-0">
              <h1 className="text-white font-semibold text-sm truncate">Lead Intelligence</h1>
              <p className="text-slate-500 text-xs truncate">Results — {searchId.slice(0, 8)}…</p>
            </div>
          </div>

          {/* Action buttons */}
          <div className="flex items-center gap-2 shrink-0">
            {/* Export buttons — Phase 11 */}
            <ExportButton searchId={searchId} format="csv" />
            <ExportButton searchId={searchId} format="excel" />

            {/* Ask AI — now an active toggle button */}
            <button
              id="ask-ai-button"
              onClick={handleAskAIToggle}
              className={`inline-flex items-center gap-2 px-3 py-2 rounded-lg border text-sm font-medium transition-all duration-150 ${
                askAiOpen
                  ? "bg-violet-600 border-violet-500 text-white"
                  : "bg-slate-900/60 border-violet-500/40 text-violet-300 hover:bg-violet-500/10 hover:border-violet-500/70"
              }`}
            >
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
              </svg>
              Ask AI
            </button>

            <button
              onClick={handleSignOut}
              className="text-slate-400 hover:text-white text-sm transition-colors px-2 py-1"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-[1400px] mx-auto px-4 sm:px-6 py-8 space-y-8">

        {/* Page title */}
        <div>
          <h2 className="text-2xl font-bold text-white tracking-tight">
            Results Dashboard
          </h2>
          <p className="text-slate-400 text-sm mt-1">
            {search
              ? `Search completed · ${qualCount} qualified leads`
              : "Loading results…"}
          </p>
        </div>

        {/* Summary cards */}
        <SummaryCards
          rawLeadsFound={search?.raw_leads_found ?? 0}
          qualifiedLeads={qualCount}
          duplicatesRemoved={search?.duplicates_removed ?? 0}
          hotLeadsCount={hotCount}
          warmLeadsCount={warmCount}
          lowPriorityCount={lowPriorityCount}
          loading={loadingSearch}
        />

        {/* AI Report Summary — always rendered */}
        <ReportSummaryCard summary={summary} loading={loadingSummary} />

        {/* Lead table */}
        <LeadTable
          leads={leads}
          loading={loadingLeads}
          onLeadClick={setSelectedLead}
        />

        {/* Ask AI Panel (Option A — inline, below table) */}
        <div ref={askAiRef}>
          <AskAIPanel
            searchId={searchId}
            isOpen={askAiOpen}
            onClose={() => setAskAiOpen(false)}
          />
        </div>

      </main>

      {/* Lead detail slide-over */}
      {selectedLead && (
        <LeadDetailSheet
          lead={selectedLead}
          onClose={() => setSelectedLead(null)}
        />
      )}
    </div>
  );
}
