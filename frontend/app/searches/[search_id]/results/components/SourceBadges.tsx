"use client";

const SOURCE_LABELS: Record<string, string> = {
  google_places: "Google",
  google: "Google",
  tavily: "Tavily",
  justdial: "JustDial",
  indiamart: "IndiaMART",
  tracxn: "Tracxn",
  startup_india: "Startup India",
  website: "Website",
  forum_signal: "Forum Signal",
};

const SOURCE_TONES: Record<string, string> = {
  google: "border-[#769FCD]/55 bg-[#769FCD]/12 text-[#253237]",
  tavily: "border-violet-300/70 bg-violet-50 text-violet-900",
  justdial: "border-amber-300/70 bg-amber-50 text-amber-900",
  indiamart: "border-indigo-300/70 bg-indigo-50 text-indigo-900",
  tracxn: "border-emerald-300/70 bg-emerald-50 text-emerald-900",
  startup_india: "border-teal-300/70 bg-teal-50 text-teal-900",
  website: "border-slate-300/70 bg-slate-50 text-slate-700",
  forum_signal: "border-slate-300/70 bg-slate-50 text-slate-700",
  unknown: "border-[#253237]/15 bg-[#F7FBFC] text-[#253237]/55",
};

function normalizeSource(source: string | null | undefined): string | null {
  if (!source) return null;
  return source.trim().toLowerCase().replace(/[\s-]+/g, "_");
}

function displaySource(source: string): string {
  return SOURCE_LABELS[source] ?? source.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function getLeadSources(
  sourcesFound?: string[] | null,
  sourceType?: string | null,
  sourcePlatform?: string | null,
): string[] {
  const raw = [...(sourcesFound ?? []), sourcePlatform, sourceType];
  const normalized = raw
    .map(normalizeSource)
    .filter((source): source is string => Boolean(source));
  return Array.from(new Set(normalized));
}

export function SourceBadges({
  sources_found,
  source_type,
  source_platform,
  maxVisible = 4,
}: {
  sources_found?: string[] | null;
  source_type?: string | null;
  source_platform?: string | null;
  maxVisible?: number;
}) {
  const sources = getLeadSources(sources_found, source_type, source_platform);

  if (sources.length === 0) {
    return <span className="select-none text-[#253237]/40">—</span>;
  }

  const visible = sources.slice(0, maxVisible);
  const hidden = sources.length - visible.length;

  return (
    <div className="flex max-w-[220px] flex-wrap gap-1.5">
      {visible.map((source) => {
        const tone = SOURCE_TONES[source] ?? SOURCE_TONES.unknown;
        return (
          <span key={source} className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-black ${tone}`}>
            {displaySource(source)}
          </span>
        );
      })}
      {hidden > 0 && (
        <span className="inline-flex items-center rounded-full border border-[#253237]/15 bg-[#F7FBFC] px-2 py-0.5 text-[11px] font-black text-[#253237]/55">
          +{hidden}
        </span>
      )}
    </div>
  );
}
