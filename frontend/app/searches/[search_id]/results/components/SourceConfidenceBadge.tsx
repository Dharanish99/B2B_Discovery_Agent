"use client";

function scoreFromConfidence(sourceConfidence?: number | null, confidenceLevel?: number | string | null): number | null {
  if (typeof sourceConfidence === "number" && Number.isFinite(sourceConfidence)) return sourceConfidence;
  if (typeof confidenceLevel === "number" && Number.isFinite(confidenceLevel)) return confidenceLevel;
  if (typeof confidenceLevel === "string") {
    const normalized = confidenceLevel.toLowerCase();
    if (normalized === "high") return 85;
    if (normalized === "medium") return 65;
    if (normalized === "low") return 35;
    const parsed = Number(confidenceLevel);
    if (Number.isFinite(parsed)) return parsed;
  }
  return null;
}

export function SourceConfidenceBadge({
  source_confidence,
  confidence_level,
  compact = false,
}: {
  source_confidence?: number | null;
  confidence_level?: number | string | null;
  compact?: boolean;
}) {
  const score = scoreFromConfidence(source_confidence, confidence_level);
  const title = "Source trust measures how complete and verified this lead data is across sources. FitScore measures business relevance.";

  if (score === null) {
    return (
      <span title={title} className="inline-flex rounded-full border border-[#253237]/15 bg-[#F7FBFC] px-2.5 py-1 text-xs font-black text-[#253237]/50">
        {compact ? "Unknown" : "Trust Unknown"}
      </span>
    );
  }

  const clamped = Math.max(0, Math.min(100, Math.round(score)));
  const tier = clamped >= 80 ? "High Trust" : clamped >= 50 ? "Medium Trust" : "Low Trust";
  const tone = clamped >= 80
    ? "border-emerald-300 bg-emerald-50 text-emerald-800"
    : clamped >= 50
      ? "border-amber-300 bg-amber-50 text-amber-800"
      : "border-rose-200 bg-rose-50 text-rose-800";

  return (
    <span title={title} className={`inline-flex whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-black ${tone}`}>
      {compact ? tier.replace(" Trust", "") : tier}
      <span className="ml-1 font-bold opacity-70">{clamped}</span>
    </span>
  );
}
