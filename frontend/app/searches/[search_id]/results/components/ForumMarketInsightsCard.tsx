"use client";

import type { ForumSummary } from "@/types/lead";

function ChipList({ items }: { items?: string[] | null }) {
  const safeItems = (items ?? []).filter(Boolean).slice(0, 8);
  if (safeItems.length === 0) return <p className="text-sm font-semibold text-[#253237]/48">—</p>;
  return (
    <div className="flex flex-wrap gap-2">
      {safeItems.map((item) => (
        <span key={item} className="chip-muted">{item}</span>
      ))}
    </div>
  );
}

export function ForumMarketInsightsCard({ summary }: { summary: ForumSummary | null }) {
  if (!summary || summary.forum_signals_count <= 0) return null;

  return (
    <section className="panel overflow-hidden">
      <div className="flex flex-col gap-2 border-b border-[#769FCD]/35 px-5 py-4 sm:px-6">
        <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/45">Forum Market Signals</p>
        <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
          <h3 className="text-xl font-black tracking-[-0.04em] text-[#253237]">Market demand context</h3>
          <span className="chip">{summary.forum_signals_count} signals</span>
        </div>
      </div>
      <div className="space-y-5 px-5 py-5 sm:px-6">
        <p className="text-sm leading-7 text-[#253237]/72">{summary.forum_market_summary || "No forum market summary available."}</p>

        <div className="grid gap-5 lg:grid-cols-3">
          <div>
            <p className="mb-2 text-xs font-black uppercase tracking-[0.18em] text-[#253237]/50">Top Pain Points</p>
            <ChipList items={summary.forum_pain_points} />
          </div>
          <div>
            <p className="mb-2 text-xs font-black uppercase tracking-[0.18em] text-[#253237]/50">Common Keywords</p>
            <ChipList items={summary.forum_keywords} />
          </div>
          <div>
            <p className="mb-2 text-xs font-black uppercase tracking-[0.18em] text-[#253237]/50">Follow-up Searches</p>
            <ChipList items={summary.suggested_search_queries} />
          </div>
        </div>

        {summary.high_intent_examples.length > 0 && (
          <div>
            <p className="mb-2 text-xs font-black uppercase tracking-[0.18em] text-[#253237]/50">High Intent Examples</p>
            <div className="grid gap-3 lg:grid-cols-3">
              {summary.high_intent_examples.slice(0, 3).map((example, index) => (
                <div key={`${example.platform ?? "forum"}-${index}`} className="rounded-2xl border border-[#769FCD]/28 bg-[#F7FBFC]/62 p-4">
                  <p className="text-xs font-black uppercase tracking-[0.14em] text-[#253237]/45">
                    {example.platform || "Forum"} · {example.buying_intent_score ?? "—"} intent
                  </p>
                  <p className="mt-2 text-sm leading-6 text-[#253237]/70">{example.excerpt || example.pain_point || "—"}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        <p className="text-xs font-semibold text-[#253237]/50">Forum signals are market insights, not verified leads.</p>
      </div>
    </section>
  );
}
