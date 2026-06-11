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

function AppBrand({ searchId }: { searchId: string }) {
  return (
    <div className="flex min-w-0 items-center gap-3">
      <span className="brand-mark shrink-0">bd</span>
      <div className="min-w-0 leading-tight">
        <h1 className="truncate text-sm font-black uppercase tracking-[0.16em] text-[#253237]/70">Results</h1>
        <p className="truncate text-xs font-semibold text-[#253237]/45">Search {searchId.slice(0, 8)}</p>
      </div>
    </div>
  );
}

function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="app-canvas flex min-h-screen items-center justify-center p-6">
      <div className="panel max-w-md space-y-5 p-8 text-center">
        <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#253237] text-lg font-black text-[#F7FBFC]">!</span>
        <p className="text-sm font-bold leading-6 text-[#253237]">{message}</p>
        <button id="retry-results-button" onClick={onRetry} className="btn-primary w-full px-5 py-3 text-sm">
          Retry
        </button>
      </div>
    </div>
  );
}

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

  const [summary,        setSummary]        = useState<string | null>(null);
  const [loadingSummary, setLoadingSummary] = useState(true);
  const [askAiOpen,      setAskAiOpen]      = useState(false);
  const askAiRef = useRef<HTMLDivElement>(null);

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

  const loadSummary = useCallback(async () => {
    try {
      setLoadingSummary(true);
      const data = await fetchReportSummary(searchId);
      setSummary(data.summary);
    } catch {
      setSummary(null);
    } finally {
      setLoadingSummary(false);
    }
  }, [searchId]);

  useEffect(() => {
    if (!searchId) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadSearch().then(() => {
      loadLeads();
      loadSummary();
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchId]);

  function handleAskAIToggle() {
    setAskAiOpen((prev) => !prev);
    if (!askAiOpen && askAiRef.current) {
      setTimeout(() => {
        askAiRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 50);
    }
  }

  async function handleSignOut() {
    await supabase.auth.signOut();
    router.replace("/login");
  }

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

  const hotCount  = search?.hot_leads_count  ?? 0;
  const warmCount = search?.warm_leads_count ?? 0;
  const qualCount = search?.qualified_leads  ?? 0;
  const notRelevantCount = leads.filter((l) => l.label === "not_relevant").length;
  const lowPriorityCount = Math.max(0, qualCount - hotCount - warmCount - notRelevantCount);

  return (
    <div className="app-canvas min-h-screen">
      <header className="app-header">
        <div className="mx-auto flex min-h-20 max-w-[1400px] flex-col gap-4 px-4 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <AppBrand searchId={searchId} />
          <div className="flex flex-wrap items-center gap-2">
            <ExportButton searchId={searchId} format="csv" />
            <ExportButton searchId={searchId} format="excel" />
            <button
              id="ask-ai-button"
              onClick={handleAskAIToggle}
              className={askAiOpen ? "btn-primary px-4 py-2.5 text-sm" : "btn-secondary px-4 py-2.5 text-sm"}
            >
              {askAiOpen ? "Close AI" : "Ask AI"}
            </button>
            <button onClick={handleSignOut} className="rounded-full px-4 py-2.5 text-sm font-bold text-[#253237]/58 hover:bg-[#769FCD]/18 hover:text-[#253237]">
              Sign out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1400px] space-y-7 px-4 py-8 sm:px-6">
        <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-end">
          <div>
            <span className="kicker">Completed search</span>
            <h2 className="mt-5 text-4xl font-black leading-tight tracking-[-0.065em] text-[#253237] sm:text-5xl">
              Results dashboard
            </h2>
            <p className="mt-3 text-sm font-semibold text-[#253237]/58">
              {search ? `${qualCount} qualified leads from this discovery run` : "Loading results"}
            </p>
          </div>
          <div className="rounded-2xl bg-[#253237] px-5 py-4 text-[#F7FBFC]">
            <p className="text-xs font-black uppercase tracking-[0.2em] text-[#F7FBFC]/55">Review order</p>
            <p className="mt-1 text-sm font-bold text-[#F7FBFC]/90">Start with the highest score and clearest match reason.</p>
          </div>
        </div>

        <SummaryCards
          rawLeadsFound={search?.raw_leads_found ?? 0}
          qualifiedLeads={qualCount}
          duplicatesRemoved={search?.duplicates_removed ?? 0}
          hotLeadsCount={hotCount}
          warmLeadsCount={warmCount}
          lowPriorityCount={lowPriorityCount}
          loading={loadingSearch}
        />

        <ReportSummaryCard summary={summary} loading={loadingSummary} />

        <LeadTable leads={leads} loading={loadingLeads} onLeadClick={setSelectedLead} />

        <div ref={askAiRef}>
          <AskAIPanel searchId={searchId} isOpen={askAiOpen} onClose={() => setAskAiOpen(false)} />
        </div>
      </main>

      {selectedLead && <LeadDetailSheet lead={selectedLead} onClose={() => setSelectedLead(null)} />}
    </div>
  );
}
