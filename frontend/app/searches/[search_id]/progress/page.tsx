"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  fetchSearchStatus,
  type SearchStatusResponse,
} from "@/lib/api/searches";
import { supabase } from "@/lib/supabase";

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

const SOURCE_LABELS: Record<string, string> = {
  google_places: "Google Places",
  tavily: "Tavily",
  apify_justdial: "JustDial",
  apify_indiamart: "IndiaMART",
  tracxn: "Tracxn",
  startup_india: "Startup India",
  apify_tracxn: "Apify Tracxn",
  forum_signal: "Forum Signals",
};

function displaySource(source: string): string {
  return SOURCE_LABELS[source] ?? source.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function displaySearchType(type?: string | null): string {
  if (!type) return "Detecting";
  return type.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function AppBrand() {
  return (
    <div className="flex items-center gap-3">
      <span className="brand-mark">bd</span>
      <span className="text-sm font-black uppercase tracking-[0.16em] text-[#253237]/64">Discovery Engine</span>
    </div>
  );
}

function StageStep({ label, state, index }: { label: string; state: "done" | "active" | "pending"; index: number }) {
  return (
    <div className={`flex items-center gap-4 rounded-2xl border p-4 transition-all ${state === "active" ? "border-[#253237]/30 bg-[#253237]/6" : "border-[#769FCD]/35 bg-[#F7FBFC]/65"}`}>
      <span className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-sm font-black ${state === "done" ? "bg-[#769FCD] text-[#253237]" : state === "active" ? "bg-[#253237] text-[#F7FBFC]" : "bg-[#769FCD]/18 text-[#253237]/48"}`}>
        {state === "done" ? "✓" : index + 1}
      </span>
      <div className="min-w-0 flex-1">
        <p className={`text-sm font-black ${state === "pending" ? "text-[#253237]/45" : "text-[#253237]"}`}>{label}</p>
        {state === "active" && <p className="mt-1 text-xs font-bold uppercase tracking-[0.14em] text-[#253237]/52">In progress</p>}
      </div>
      {state === "active" && (
        <span className="inline-flex gap-1" aria-hidden="true">
          {[0, 1, 2].map((i) => <span key={i} className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#253237]" style={{ animationDelay: `${i * 120}ms` }} />)}
        </span>
      )}
    </div>
  );
}

export default function SearchProgressPage() {
  const params = useParams();
  const router = useRouter();
  const searchId = params.search_id as string;

  const [statusData, setStatusData] = useState<SearchStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retrying, setRetrying] = useState(false);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (!searchId) return;

    const poll = async () => {
      try {
        const data = await fetchSearchStatus(searchId);
        setStatusData(data);
        setError(null);

        if (data.status === "completed" || data.status === "failed") {
          if (intervalRef.current) clearInterval(intervalRef.current);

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
        if (msg.includes("404") || msg.includes("not found")) setError("Search not found.");
        else setError("Connection lost — retrying.");
      }
    };

    poll();
    intervalRef.current = setInterval(poll, POLL_INTERVAL_MS);
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchId]);

  function getStageState(stageLabel: string): "done" | "active" | "pending" {
    const currentStage = statusData?.current_stage;
    const st = statusData?.status;

    if (st === "completed") return "done";
    if (st === "failed") return "pending";

    const currentIdx = PIPELINE_STAGES.indexOf(currentStage as PipelineStage);
    const thisIdx = PIPELINE_STAGES.indexOf(stageLabel as PipelineStage);

    if (currentIdx === -1) return "pending";
    if (thisIdx < currentIdx) return "done";
    if (thisIdx === currentIdx) return "active";
    return "pending";
  }

  async function handleRetry() {
    if (!statusData?.search_id) return;
    setRetrying(true);
    try {
      router.push("/profile/new");
    } finally {
      setRetrying(false);
    }
  }

  async function handleSignOut() {
    await supabase.auth.signOut();
    router.replace("/login");
  }

  const isFailed    = statusData?.status === "failed";
  const isCompleted = statusData?.status === "completed";
  const isActive    = statusData?.status === "running" || statusData?.status === "queued";

  const activeIndex = PIPELINE_STAGES.findIndex((s) => getStageState(s) === "active");
  const completedCount = isCompleted ? PIPELINE_STAGES.length : PIPELINE_STAGES.filter((s) => getStageState(s) === "done").length;
  const progress = Math.round((completedCount / PIPELINE_STAGES.length) * 100);

  return (
    <div className="app-canvas min-h-screen">
      <header className="app-header">
        <div className="mx-auto flex h-20 max-w-3xl items-center justify-between px-4 sm:px-6">
          <AppBrand />
          <button onClick={handleSignOut} className="rounded-full px-4 py-2 text-sm font-bold text-[#253237]/62 hover:bg-[#769FCD]/18 hover:text-[#253237]">
            Sign out
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6 sm:py-14">
        <div className="mb-9">
          <span className="kicker">Discovery run</span>
          <h1 className="mt-5 text-4xl font-black leading-tight tracking-[-0.065em] text-[#253237] sm:text-5xl">
            {isCompleted ? "Discovery complete" : isFailed ? "Discovery needs attention" : "Discovery is running"}
          </h1>
          <p className="mt-3 max-w-2xl text-sm leading-7 text-[#253237]/65">
            {isCompleted
              ? "Your leads are ready to review."
              : isFailed
              ? "Something stopped the discovery run. You can return to the profile and try again."
              : "You can leave this page. The backend continues running while the interface checks the latest status."}
          </p>
        </div>

        {error && !isFailed && <div className="alert-box mb-6">{error}</div>}

        <section className="panel p-5 sm:p-6">
          <div className="mb-6 flex flex-col justify-between gap-4 border-b border-[#769FCD]/35 pb-5 sm:flex-row sm:items-end">
            <div>
              <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/45">Pipeline Progress</p>
              <p className="mt-2 text-3xl font-black tracking-[-0.06em] text-[#253237]">{progress}%</p>
            </div>
            <div className="h-3 w-full overflow-hidden rounded-full bg-[#769FCD]/20 sm:w-56">
              <div className="h-full rounded-full bg-[#253237] transition-all duration-500" style={{ width: `${progress}%` }} />
            </div>
          </div>

          <div className="mb-6 grid gap-3 sm:grid-cols-3">
            <div className="rounded-2xl border border-[#769FCD]/35 bg-[#F7FBFC]/70 p-4">
              <p className="text-xs font-black uppercase tracking-[0.14em] text-[#253237]/45">Search Mode</p>
              <p className="mt-1 text-sm font-black text-[#253237]">{statusData?.search_mode === "deep" ? "Deep Search" : "Normal Search"}</p>
            </div>
            <div className="rounded-2xl border border-[#769FCD]/35 bg-[#F7FBFC]/70 p-4">
              <p className="text-xs font-black uppercase tracking-[0.14em] text-[#253237]/45">Detected Type</p>
              <p className="mt-1 text-sm font-black text-[#253237]">{displaySearchType(statusData?.detected_search_type)}</p>
            </div>
            <div className="rounded-2xl border border-[#769FCD]/35 bg-[#F7FBFC]/70 p-4">
              <p className="text-xs font-black uppercase tracking-[0.14em] text-[#253237]/45">Selected Sources</p>
              <p className="mt-1 text-sm font-black text-[#253237]">{statusData?.selected_sources?.length ?? 0}</p>
            </div>
          </div>

          {(statusData?.selected_sources?.length ?? 0) > 0 && (
            <div className="mb-6 rounded-2xl border border-[#769FCD]/35 bg-[#F7FBFC]/70 p-4">
              <p className="mb-3 text-xs font-black uppercase tracking-[0.14em] text-[#253237]/45">Pipeline Sources</p>
              <div className="flex flex-wrap gap-2">
                {statusData?.selected_sources?.map((source) => (
                  <span key={source} className="chip">{displaySource(source)}</span>
                ))}
              </div>
              {statusData?.skipped_sources && Object.keys(statusData.skipped_sources).length > 0 && (
                <details className="mt-4">
                  <summary className="cursor-pointer text-xs font-black uppercase tracking-[0.14em] text-[#253237]/50">Skipped sources</summary>
                  <div className="mt-3 space-y-2">
                    {Object.entries(statusData.skipped_sources).map(([source, reason]) => (
                      <p key={source} className="text-xs font-semibold leading-5 text-[#253237]/62">
                        <span className="font-black text-[#253237]/75">{displaySource(source)}:</span> {reason}
                      </p>
                    ))}
                  </div>
                </details>
              )}
            </div>
          )}

          <div className="space-y-3">
            {PIPELINE_STAGES.map((stage, index) => (
              <StageStep key={stage} label={stage} index={index} state={getStageState(stage)} />
            ))}
          </div>

          <div className="mt-6 border-t border-[#769FCD]/35 pt-5">
            <p className="mb-4 text-xs font-black uppercase tracking-[0.2em] text-[#253237]/45">Live counts</p>
            <div className="grid gap-3 sm:grid-cols-3">
              {[
                { label: "Raw Leads", value: statusData?.raw_leads_found ?? 0 },
                { label: "Qualified", value: statusData?.qualified_leads ?? 0 },
                { label: "Duplicates Removed", value: statusData?.duplicates_removed ?? 0 },
              ].map(({ label, value }) => (
                <div key={label} className="rounded-2xl border border-[#769FCD]/35 bg-[#F7FBFC]/70 p-4 text-center">
                  <p className="text-3xl font-black tabular-nums tracking-[-0.05em] text-[#253237]">{value}</p>
                  <p className="mt-1 text-xs font-bold uppercase tracking-[0.13em] text-[#253237]/45">{label}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="mt-6 flex items-center gap-3 rounded-2xl bg-[#253237] p-4 text-[#F7FBFC]">
            <span className="h-2.5 w-2.5 rounded-full bg-[#769FCD]" />
            <span className="text-sm font-bold">
              {isCompleted
                ? "All stages complete"
                : isFailed
                ? "Job stopped"
                : statusData?.current_stage
                ? `Running: ${statusData.current_stage}`
                : statusData?.status === "queued"
                ? "Waiting to start"
                : activeIndex >= 0
                ? `Working on stage ${activeIndex + 1}`
                : "Processing"}
            </span>
          </div>
        </section>

        {isFailed && (
          <div className="alert-box mt-6 space-y-4">
            <p>Something went wrong during lead discovery. Try again with the same or updated profile.</p>
            <button id="retry-search-button" onClick={handleRetry} disabled={retrying} className="btn-secondary w-full px-5 py-3 text-sm">
              {retrying ? "Redirecting" : "← Edit profile & try again"}
            </button>
          </div>
        )}

        {isCompleted && (
          <div className="mt-6 grid gap-3 sm:grid-cols-[1fr_14rem]">
            <Link id="view-results-button" href={`/searches/${searchId}/results`} className="btn-primary px-6 py-4 text-center text-base">
              View results →
            </Link>
            <Link href="/profile/new" className="btn-secondary px-6 py-4 text-center text-base">
              New search
            </Link>
          </div>
        )}

        {isActive && (
          <p className="mt-6 text-center text-xs font-semibold text-[#253237]/45">
            Status refreshes every {POLL_INTERVAL_MS / 1000}s · Search {searchId.slice(0, 8)}
          </p>
        )}
      </main>
    </div>
  );
}
