"use client";

interface SummaryCardsProps {
  rawLeadsFound: number;
  qualifiedLeads: number;
  duplicatesRemoved: number;
  hotLeadsCount: number;
  warmLeadsCount: number;
  lowPriorityCount: number;
  loading?: boolean;
}

interface CardDef {
  label: string;
  value: number;
  accent: string;
  icon: React.ReactNode;
}

function SkeletonCard() {
  return (
    <div className="bg-slate-900/60 border border-slate-800/60 rounded-2xl p-5 animate-pulse">
      <div className="h-4 bg-slate-700/60 rounded w-2/3 mb-3" />
      <div className="h-9 bg-slate-700/60 rounded w-1/2" />
    </div>
  );
}

function MetricCard({ label, value, accent, icon }: CardDef) {
  return (
    <div
      className={`bg-slate-900/60 backdrop-blur-xl border border-slate-800/60 rounded-2xl p-5 flex items-center gap-4 hover:border-slate-700/60 transition-all duration-200`}
    >
      <div className={`w-12 h-12 rounded-xl flex items-center justify-center shrink-0 ${accent}`}>
        {icon}
      </div>
      <div>
        <p className="text-slate-400 text-xs font-medium uppercase tracking-wide">{label}</p>
        <p className="text-white text-3xl font-bold tabular-nums leading-tight">{value.toLocaleString()}</p>
      </div>
    </div>
  );
}

export function SummaryCards({
  rawLeadsFound,
  qualifiedLeads,
  duplicatesRemoved,
  hotLeadsCount,
  warmLeadsCount,
  lowPriorityCount,
  loading = false,
}: SummaryCardsProps) {
  if (loading) {
    return (
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {Array.from({ length: 6 }).map((_, i) => <SkeletonCard key={i} />)}
      </div>
    );
  }

  const cards: CardDef[] = [
    {
      label: "Raw Leads Found",
      value: rawLeadsFound,
      accent: "bg-violet-500/20 text-violet-400",
      icon: (
        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
        </svg>
      ),
    },
    {
      label: "Qualified Leads",
      value: qualifiedLeads,
      accent: "bg-emerald-500/20 text-emerald-400",
      icon: (
        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
      ),
    },
    {
      label: "Duplicates Removed",
      value: duplicatesRemoved,
      accent: "bg-slate-500/20 text-slate-400",
      icon: (
        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
        </svg>
      ),
    },
    {
      label: "Hot Leads",
      value: hotLeadsCount,
      accent: "bg-rose-500/20 text-rose-400",
      icon: (
        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M17.657 18.657A8 8 0 016.343 7.343S7 9 9 10c0-2 .5-5 2.986-7C14 5 16.09 5.777 17.656 7.343A7.975 7.975 0 0120 13a7.975 7.975 0 01-2.343 5.657z" />
          <path strokeLinecap="round" strokeLinejoin="round" d="M9.879 16.121A3 3 0 1012.015 11L11 14H9c0 .768.293 1.536.879 2.121z" />
        </svg>
      ),
    },
    {
      label: "Warm Leads",
      value: warmLeadsCount,
      accent: "bg-amber-500/20 text-amber-400",
      icon: (
        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
        </svg>
      ),
    },
    {
      label: "Low Priority",
      value: lowPriorityCount,
      accent: "bg-slate-600/30 text-slate-500",
      icon: (
        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
      ),
    },
  ];

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
      {cards.map((card) => (
        <MetricCard key={card.label} {...card} />
      ))}
    </div>
  );
}
