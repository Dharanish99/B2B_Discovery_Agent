"use client";

interface ReportSummaryCardProps {
  summary: string | null;
  loading: boolean;
}

function SkeletonLines() {
  return (
    <div className="space-y-2.5 py-1">
      <div className="h-4 w-full animate-pulse rounded-full bg-[#769FCD]/24" />
      <div className="h-4 w-[92%] animate-pulse rounded-full bg-[#769FCD]/20" />
      <div className="h-4 w-[84%] animate-pulse rounded-full bg-[#769FCD]/18" />
      <div className="h-4 w-[76%] animate-pulse rounded-full bg-[#769FCD]/16" />
    </div>
  );
}

export function ReportSummaryCard({ summary, loading }: ReportSummaryCardProps) {
  const isFallback = summary === "Summary generation failed. Please review the lead table directly.";

  return (
    <section className="panel overflow-hidden">
      <div className="flex flex-col gap-2 border-b border-[#769FCD]/35 px-5 py-4 sm:px-6">
        <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/45">Search Summary</p>
        <h3 className="text-xl font-black tracking-[-0.04em] text-[#253237]">AI-written report note</h3>
      </div>
      <div className="px-5 py-5 sm:px-6">
        {loading ? (
          <SkeletonLines />
        ) : summary ? (
          <p className={`text-sm leading-7 ${isFallback ? "italic text-[#253237]/48" : "text-[#253237]/72"}`}>{summary}</p>
        ) : (
          <p className="text-sm italic text-[#253237]/48">Summary not available. Please review the lead table directly.</p>
        )}
      </div>
    </section>
  );
}
