"use client";

import { useEffect, useState } from "react";
import { fetchSearchTrace, type SearchTraceResponse } from "@/lib/api/searches";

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

function label(value: string): string {
  return SOURCE_LABELS[value] ?? value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function SeverityBadge({ severity }: { severity: string }) {
  const tone =
    severity === "error" || severity === "critical"
      ? "border-red-200 bg-red-50 text-red-700"
      : severity === "warning"
        ? "border-amber-200 bg-amber-50 text-amber-700"
        : "border-[#769FCD]/25 bg-[#D6E6F2]/45 text-[#253237]/70";
  return <span className={`rounded-full border px-2 py-0.5 text-[10px] font-black uppercase tracking-[0.12em] ${tone}`}>{severity}</span>;
}

function MetricList({ data }: { data?: Record<string, unknown> }) {
  const entries = Object.entries(data ?? {}).filter(([, value]) => value !== null && value !== undefined);
  if (!entries.length) return <p className="text-xs font-semibold text-[#253237]/50">No metrics recorded yet.</p>;
  return (
    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
      {entries.slice(0, 12).map(([key, value]) => (
        <div key={key} className="rounded-xl border border-[#769FCD]/18 bg-[#F7FBFC]/65 p-3">
          <p className="truncate text-[10px] font-black uppercase tracking-[0.12em] text-[#253237]/45">{key.replace(/_/g, " ")}</p>
          <p className="mt-1 truncate text-sm font-black text-[#253237]">{typeof value === "object" ? "View metadata" : String(value)}</p>
        </div>
      ))}
    </div>
  );
}

export function SearchTracePanel({ searchId }: { searchId: string }) {
  const [trace, setTrace] = useState<SearchTraceResponse | null | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;
    fetchSearchTrace(searchId)
      .then((data) => {
        if (!cancelled) setTrace(data);
      })
      .catch(() => {
        if (!cancelled) setTrace(null);
      });
    return () => {
      cancelled = true;
    };
  }, [searchId]);

  const loading = trace === undefined;
  const summary = trace?.summary;
  const providerResults = Object.entries(summary?.provider_results ?? {});

  return (
    <section className="panel-soft p-5">
      <details>
        <summary className="cursor-pointer text-xs font-black uppercase tracking-[0.18em] text-[#253237]/50">
          Backend Trace
        </summary>

        {loading && <p className="mt-4 text-sm font-semibold text-[#253237]/55">Loading trace...</p>}

        {!loading && !trace && (
          <p className="mt-4 text-sm font-semibold text-[#253237]/55">No trace events are available for this search.</p>
        )}

        {trace && (
          <div className="mt-5 space-y-5">
            <div className="flex flex-wrap gap-2">
              {(summary?.selected_sources ?? []).map((source) => (
                <span key={source} className="chip">{label(source)}</span>
              ))}
            </div>

            {(summary?.main_warnings ?? []).length > 0 && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
                <p className="text-xs font-black uppercase tracking-[0.14em] text-amber-700">Warnings</p>
                <div className="mt-2 space-y-1">
                  {summary?.main_warnings?.slice(0, 6).map((warning) => (
                    <p key={warning} className="text-sm font-semibold text-amber-800">{warning}</p>
                  ))}
                </div>
              </div>
            )}

            {(summary?.skipped_sources ?? []).length > 0 && (
              <div>
                <p className="text-xs font-black uppercase tracking-[0.14em] text-[#253237]/50">Skipped Sources</p>
                <div className="mt-2 grid gap-2 lg:grid-cols-2">
                  {summary?.skipped_sources?.map((item) => (
                    <p key={`${item.source}-${item.reason}`} className="text-xs font-semibold leading-5 text-[#253237]/62">
                      <span className="font-black text-[#253237]/80">{label(item.source)}:</span> {item.reason}
                    </p>
                  ))}
                </div>
              </div>
            )}

            {providerResults.length > 0 && (
              <div>
                <p className="text-xs font-black uppercase tracking-[0.14em] text-[#253237]/50">Provider Results</p>
                <div className="mt-2 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {providerResults.map(([source, result]) => (
                    <div key={source} className="rounded-xl border border-[#769FCD]/18 bg-[#F7FBFC]/65 p-4">
                      <p className="text-sm font-black text-[#253237]">{label(source)}</p>
                      <p className="mt-1 text-xs font-semibold text-[#253237]/58">{String(result.status ?? "unknown")}</p>
                      {typeof result.reason === "string" && <p className="mt-2 text-xs font-semibold leading-5 text-[#253237]/62">{result.reason}</p>}
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div>
              <p className="text-xs font-black uppercase tracking-[0.14em] text-[#253237]/50">Enrichment</p>
              <div className="mt-2"><MetricList data={summary?.enrichment} /></div>
            </div>

            <div>
              <p className="text-xs font-black uppercase tracking-[0.14em] text-[#253237]/50">Scoring</p>
              <div className="mt-2"><MetricList data={summary?.scoring} /></div>
            </div>

            <div>
              <p className="text-xs font-black uppercase tracking-[0.14em] text-[#253237]/50">Timeline</p>
              <div className="mt-3 space-y-2">
                {trace.events.slice(0, 80).map((event) => (
                  <div key={event.id ?? event.event_index} className="rounded-xl border border-[#769FCD]/16 bg-white/55 p-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <SeverityBadge severity={event.severity} />
                      <span className="text-xs font-black text-[#253237]/65">{event.event_index}. {event.stage}</span>
                      {event.provider && <span className="text-xs font-semibold text-[#253237]/45">{event.provider}</span>}
                    </div>
                    <p className="mt-2 text-sm font-semibold text-[#253237]/78">{event.message}</p>
                    {(event.counts && Object.keys(event.counts).length > 0) || (event.metadata && Object.keys(event.metadata).length > 0) ? (
                      <details className="mt-2">
                        <summary className="cursor-pointer text-[11px] font-black uppercase tracking-[0.12em] text-[#253237]/45">Technical metadata</summary>
                        <pre className="mt-2 max-h-64 overflow-auto rounded-lg bg-[#253237] p-3 text-xs text-[#F7FBFC]">
                          {JSON.stringify({ counts: event.counts, metadata: event.metadata, error: event.error_message }, null, 2)}
                        </pre>
                      </details>
                    ) : null}
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </details>
    </section>
  );
}
