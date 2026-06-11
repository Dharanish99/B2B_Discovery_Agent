"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  fetchSearchStatus,
  createSearch,
  type SearchStatus,
  type SearchStatusResponse,
} from "@/lib/api/searches";
import { supabase } from "@/lib/supabase";

// ── Constants ─────────────────────────────────────────────────────────────────

const POLL_INTERVAL_MS = 4000;

const PIPELINE_STAGES = [
  "Generating search queries",
  "Searching public sources",
  "Extracting business data",
  "Removing duplicates",
  "Ranking leads",
  "Preparing report",
] as const;

type PipelineStage = (typeof PIPELINE_STAGES)[number];

// ── Stage step component ──────────────────────────────────────────────────────

function StageStep({
  label,
  state,
}: {
  label: string;
  state: "done" | "active" | "pending";
}) {
  return (
    <div className="flex items-center gap-4">
      {/* Icon */}
      <div className="relative flex-shrink-0">
        {state === "done" && (
          <div className="w-8 h-8 rounded-full bg-emerald-500/20 border border-emerald-500/40 flex items-center justify-center">
            <svg className="w-4 h-4 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
            </svg>
          </div>
        )}
        {state === "active" && (
          <div className="w-8 h-8 rounded-full bg-violet-500/20 border border-violet-500/50 flex items-center justify-center">
            <svg className="w-4 h-4 text-violet-400 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
          </div>
        )}
        {state === "pending" && (
          <div className="w-8 h-8 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center">
            <div className="w-2 h-2 rounded-full bg-slate-600" />
          </div>
        )}
      </div>

      {/* Label */}
      <span
        className={`text-sm font-medium transition-colors ${
          state === "done"
            ? "text-emerald-400"
            : state === "active"
            ? "text-white"
            : "text-slate-600"
        }`}
      >
        {label}
      </span>
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function SearchProgressPage() {
  const params = useParams();
  const router = useRouter();
  const searchId = params.search_id as string;

  const [statusData, setStatusData] = useState<SearchStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retrying, setRetrying] = useState(false);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // ── Polling ───────────────────────────────────────────────────────────────

  useEffect(() => {
    if (!searchId) return;

    const poll = async () => {
      try {
        const data = await fetchSearchStatus(searchId);
        setStatusData(data);
        setError(null);

        if (data.status === "completed" || data.status === "failed") {
          if (intervalRef.current) clearInterval(intervalRef.current);

          // Auto-redirect to results after a brief pause so user sees "complete"
          if (data.status === "completed") {
            setTimeout(() => {
              router.push(`/searches/${searchId}/results`);
            }, 1500);
          }
        }
      } catch (err: unknown) {
        if (err instanceof Error && err.message === "UNAUTHORIZED") {
          router.replace("/login");
          return;
        }
        const msg = err instanceof Error ? err.message : "Unknown error";
        if (msg.includes("404") || msg.includes("not found")) {
          setError("Search not found.");
        } else {
          setError("Connection lost — retrying...");
        }
      }
    };

    poll(); // Immediate first call
    intervalRef.current = setInterval(poll, POLL_INTERVAL_MS);
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchId]);

  // ── Stage helpers ─────────────────────────────────────────────────────────

  function getStageState(stageLabel: string): "done" | "active" | "pending" {
    const currentStage = statusData?.current_stage;
    const st = statusData?.status;

    if (st === "completed") return "done";
    if (st === "failed") return "pending";

    const currentIdx = PIPELINE_STAGES.indexOf(
      currentStage as PipelineStage
    );
    const thisIdx = PIPELINE_STAGES.indexOf(stageLabel as PipelineStage);

    if (currentIdx === -1) return "pending";
    if (thisIdx < currentIdx) return "done";
    if (thisIdx === currentIdx) return "active";
    return "pending";
  }

  // ── Retry handler ─────────────────────────────────────────────────────────

  async function handleRetry() {
    if (!statusData?.search_id) return;
    setRetrying(true);
    try {
      // We need the profile ID — fetch it from the status endpoint context
      // For now, direct user to the profile page to restart
      router.push("/profile/new");
    } finally {
      setRetrying(false);
    }
  }

  async function handleSignOut() {
    await supabase.auth.signOut();
    router.replace("/login");
  }

  // ── Render ────────────────────────────────────────────────────────────────

  const isFailed    = statusData?.status === "failed";
  const isCompleted = statusData?.status === "completed";
  const isActive    = statusData?.status === "running" || statusData?.status === "queued";

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-950 via-slate-900 to-slate-950">
      {/* Header */}
      <header className="border-b border-slate-800/60 bg-slate-950/80 backdrop-blur-xl sticky top-0 z-10">
        <div className="max-w-2xl mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-violet-600 flex items-center justify-center">
              <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
              </svg>
            </div>
            <span className="text-white font-semibold text-sm">Lead Intelligence</span>
          </div>
          <button onClick={handleSignOut} className="text-slate-400 hover:text-white text-sm transition-colors">
            Sign out
          </button>
        </div>
      </header>

      <main className="max-w-2xl mx-auto px-4 py-12">
        {/* Title */}
        <div className="mb-10">
          <h1 className="text-3xl font-bold text-white tracking-tight">
            {isCompleted
              ? "Discovery Complete!"
              : isFailed
              ? "Discovery Encountered an Issue"
              : "Discovering Leads…"}
          </h1>
          <p className="text-slate-400 mt-2 text-sm">
            {isCompleted
              ? "Your leads are ready to review."
              : isFailed
              ? "Something went wrong during lead discovery."
              : "This usually takes 1–3 minutes. You can leave this page — we'll keep running."}
          </p>
        </div>

        {/* Network error banner */}
        {error && !isFailed && (
          <div className="bg-amber-500/10 border border-amber-500/30 text-amber-400 text-sm rounded-lg px-4 py-3 mb-6">
            {error}
          </div>
        )}

        {/* Main card */}
        <div className="bg-slate-900/60 backdrop-blur-xl border border-slate-800/60 rounded-2xl p-6 space-y-6">

          {/* Stage stepper */}
          <div>
            <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-5">
              Pipeline Progress
            </h2>
            <div className="space-y-4">
              {PIPELINE_STAGES.map((stage) => (
                <StageStep
                  key={stage}
                  label={stage}
                  state={getStageState(stage)}
                />
              ))}
            </div>
          </div>

          {/* Live counters */}
          <div className="border-t border-slate-800/60 pt-5">
            <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-4">
              Live Counts
            </h2>
            <div className="grid grid-cols-3 gap-4">
              {[
                { label: "Raw Leads", value: statusData?.raw_leads_found ?? 0 },
                { label: "Qualified", value: statusData?.qualified_leads ?? 0 },
                { label: "Duplicates Removed", value: statusData?.duplicates_removed ?? 0 },
              ].map(({ label, value }) => (
                <div
                  key={label}
                  className="bg-slate-800/40 border border-slate-700/40 rounded-xl p-4 text-center"
                >
                  <p className="text-2xl font-bold text-white">{value}</p>
                  <p className="text-xs text-slate-500 mt-1">{label}</p>
                </div>
              ))}
            </div>
          </div>

          {/* Status indicator */}
          <div className="flex items-center gap-3">
            <div
              className={`w-2 h-2 rounded-full ${
                isCompleted
                  ? "bg-emerald-400"
                  : isFailed
                  ? "bg-red-400"
                  : "bg-violet-400 animate-pulse"
              }`}
            />
            <span className="text-sm text-slate-400">
              {isCompleted
                ? "All stages complete"
                : isFailed
                ? "Job stopped"
                : statusData?.current_stage
                ? `Running: ${statusData.current_stage}`
                : statusData?.status === "queued"
                ? "Waiting to start…"
                : "Processing…"}
            </span>
          </div>
        </div>

        {/* Failed state */}
        {isFailed && (
          <div className="mt-6 bg-red-500/10 border border-red-500/30 rounded-2xl p-6 space-y-4">
            <div className="flex items-start gap-3">
              <svg className="w-5 h-5 text-red-400 shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.962-.833-2.732 0L4.072 16.5c-.77.833.193 2.5 1.732 2.5z" />
              </svg>
              <div>
                <p className="text-red-300 font-medium">Something went wrong during lead discovery.</p>
                <p className="text-red-400/70 text-sm mt-1">
                  Our team has been notified. You can try again with the same or a different profile.
                </p>
              </div>
            </div>
            <button
              id="retry-search-button"
              onClick={handleRetry}
              disabled={retrying}
              className="w-full bg-slate-800 hover:bg-slate-700 text-white font-medium rounded-xl py-3 text-sm transition-colors flex items-center justify-center gap-2"
            >
              {retrying ? "Redirecting…" : "← Edit Profile & Try Again"}
            </button>
          </div>
        )}

        {/* Completed state — explicit CTA, no auto-redirect */}
        {isCompleted && (
          <div className="mt-6 space-y-3">
            <Link
              id="view-results-button"
              href={`/searches/${searchId}/results`}
              className="block w-full bg-violet-600 hover:bg-violet-500 text-white font-semibold rounded-xl py-3.5 text-base transition-all duration-200 text-center shadow-lg shadow-violet-500/20"
            >
              View Results →
            </Link>
            <Link
              href="/profile/new"
              className="block w-full bg-slate-800 hover:bg-slate-700 text-slate-300 font-medium rounded-xl py-3 text-sm transition-colors text-center"
            >
              Start a New Search
            </Link>
          </div>
        )}

        {/* Active — small helper */}
        {isActive && (
          <p className="text-center text-xs text-slate-600 mt-6">
            Polling every {POLL_INTERVAL_MS / 1000}s &middot; Search ID: {searchId}
          </p>
        )}
      </main>
    </div>
  );
}
