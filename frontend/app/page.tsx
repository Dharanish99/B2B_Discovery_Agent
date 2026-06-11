/**
 * Root landing page — B2B Lead Intelligence Platform
 *
 * Full marketing landing page with hero, feature cards, pipeline walkthrough,
 * and CTA sections. Links to /login and /signup for authenticated flows.
 */

import Link from "next/link";

// ── Icon components (inline SVG, no external deps needed) ─────────────────────

function IconBrain() {
  return (
    <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M9.75 3.104v5.714a2.25 2.25 0 01-.659 1.591L5 14.5M9.75 3.104c-.251.023-.501.05-.75.082m.75-.082a24.301 24.301 0 014.5 0m0 0v5.714c0 .597.237 1.17.659 1.591L19.8 15m-4.05-11.896A24.301 24.301 0 0114.25 3m0 0c.249.023.499.05.748.082M9 16.5l-4.5 4.5M15 16.5l4.5 4.5M12 21v-4.5" />
    </svg>
  );
}

function IconSearch() {
  return (
    <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 15.803 7.5 7.5 0 0015.803 15.803z" />
    </svg>
  );
}

function IconMapPin() {
  return (
    <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M15 10.5a3 3 0 11-6 0 3 3 0 016 0z" />
      <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 10.5c0 7.142-7.5 11.25-7.5 11.25S4.5 17.642 4.5 10.5a7.5 7.5 0 1115 0z" />
    </svg>
  );
}

function IconZap() {
  return (
    <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 13.5l10.5-11.25L12 10.5h8.25L9.75 21.75 12 13.5H3.75z" />
    </svg>
  );
}

function IconShield() {
  return (
    <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M9 12.75L11.25 15 15 9.75m-3-7.036A11.959 11.959 0 013.598 6 11.99 11.99 0 003 9.749c0 5.592 3.824 10.29 9 11.623 5.176-1.332 9-6.03 9-11.622 0-1.31-.21-2.571-.598-3.751h-.152c-3.196 0-6.1-1.248-8.25-3.285z" />
    </svg>
  );
}

function IconChart() {
  return (
    <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M3 13.125C3 12.504 3.504 12 4.125 12h2.25c.621 0 1.125.504 1.125 1.125v6.75C7.5 20.496 6.996 21 6.375 21h-2.25A1.125 1.125 0 013 19.875v-6.75zM9.75 8.625c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125v11.25c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 01-1.125-1.125V8.625zM16.5 4.125c0-.621.504-1.125 1.125-1.125h2.25C20.496 3 21 3.504 21 4.125v15.75c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 01-1.125-1.125V4.125z" />
    </svg>
  );
}

function IconGlobe() {
  return (
    <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 21a9.004 9.004 0 008.716-6.747M12 21a9.004 9.004 0 01-8.716-6.747M12 21c2.485 0 4.5-4.03 4.5-9S14.485 3 12 3m0 18c-2.485 0-4.5-4.03-4.5-9S9.515 3 12 3m0 0a8.997 8.997 0 017.843 4.582M12 3a8.997 8.997 0 00-7.843 4.582m15.686 0A11.953 11.953 0 0112 10.5c-2.998 0-5.74-1.1-7.843-2.918m15.686 0A8.959 8.959 0 0121 12c0 .778-.099 1.533-.284 2.253m0 0A17.919 17.919 0 0112 16.5c-3.162 0-6.133-.815-8.716-2.247m0 0A9.015 9.015 0 013 12c0-1.605.42-3.113 1.157-4.418" />
    </svg>
  );
}

function IconCheck() {
  return (
    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
    </svg>
  );
}

function IconArrowRight() {
  return (
    <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3" />
    </svg>
  );
}

// ── Feature card ──────────────────────────────────────────────────────────────

function FeatureCard({
  icon,
  title,
  description,
  badge,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  badge?: string;
}) {
  return (
    <div className="group relative bg-slate-900/60 hover:bg-slate-800/60 backdrop-blur-xl border border-slate-800/60 hover:border-violet-500/30 rounded-2xl p-6 transition-all duration-300">
      {badge && (
        <span className="absolute top-4 right-4 bg-violet-600/20 text-violet-400 text-[10px] font-bold uppercase tracking-widest px-2.5 py-1 rounded-full border border-violet-500/30">
          {badge}
        </span>
      )}
      <div className="w-12 h-12 rounded-xl bg-violet-600/15 border border-violet-500/20 flex items-center justify-center text-violet-400 mb-4 group-hover:bg-violet-600/25 transition-colors">
        {icon}
      </div>
      <h3 className="text-white font-semibold text-lg mb-2">{title}</h3>
      <p className="text-slate-400 text-sm leading-relaxed">{description}</p>
    </div>
  );
}

// ── Pipeline step ─────────────────────────────────────────────────────────────

function PipelineStep({
  step,
  label,
  description,
  isLast,
}: {
  step: string;
  label: string;
  description: string;
  isLast?: boolean;
}) {
  return (
    <div className="flex gap-5">
      <div className="flex flex-col items-center">
        <div className="w-10 h-10 rounded-full bg-violet-600/20 border border-violet-500/40 flex items-center justify-center text-violet-400 text-sm font-bold shrink-0">
          {step}
        </div>
        {!isLast && (
          <div className="flex-1 w-px bg-gradient-to-b from-violet-500/30 to-transparent mt-2" style={{ minHeight: "40px" }} />
        )}
      </div>
      <div className="pb-8">
        <p className="text-white font-semibold">{label}</p>
        <p className="text-slate-500 text-sm mt-1 leading-relaxed">{description}</p>
      </div>
    </div>
  );
}

// ── Stat card ─────────────────────────────────────────────────────────────────

function StatCard({ value, label }: { value: string; label: string }) {
  return (
    <div className="text-center">
      <p className="text-4xl font-black text-white tracking-tight">{value}</p>
      <p className="text-slate-400 text-sm mt-1">{label}</p>
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function HomePage() {
  return (
    <div className="min-h-screen bg-slate-950 text-white overflow-x-hidden">

      {/* ── Background ambient glows ─────────────────────────────────────────── */}
      <div className="fixed inset-0 pointer-events-none overflow-hidden">
        <div className="absolute -top-40 left-1/2 -translate-x-1/2 w-[900px] h-[600px] bg-violet-700/8 rounded-full blur-[120px]" />
        <div className="absolute top-1/2 -left-60 w-[500px] h-[500px] bg-blue-700/5 rounded-full blur-[100px]" />
        <div className="absolute bottom-0 right-0 w-[600px] h-[400px] bg-violet-600/5 rounded-full blur-[120px]" />
      </div>

      {/* ── Nav ──────────────────────────────────────────────────────────────── */}
      <nav className="relative z-10 border-b border-slate-800/50 bg-slate-950/80 backdrop-blur-xl">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          {/* Logo */}
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-violet-600 flex items-center justify-center shadow-lg shadow-violet-500/30">
              <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
                <path strokeLinecap="round" strokeLinejoin="round" d="M15 11a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>
            </div>
            <span className="text-white font-bold text-lg tracking-tight">
              Lead<span className="text-violet-400">IQ</span>
            </span>
          </div>

          {/* Nav links */}
          <div className="hidden md:flex items-center gap-8 text-sm text-slate-400">
            <a href="#features" className="hover:text-white transition-colors">Features</a>
            <a href="#how-it-works" className="hover:text-white transition-colors">How it works</a>
          </div>

          {/* Auth buttons */}
          <div className="flex items-center gap-3">
            <Link
              href="/login"
              id="nav-login-button"
              className="text-slate-300 hover:text-white text-sm font-medium transition-colors px-3 py-1.5"
            >
              Sign in
            </Link>
            <Link
              href="/signup"
              id="nav-signup-button"
              className="bg-violet-600 hover:bg-violet-500 text-white text-sm font-semibold px-4 py-2 rounded-lg transition-all duration-200 shadow-lg shadow-violet-500/20"
            >
              Get started
            </Link>
          </div>
        </div>
      </nav>

      {/* ── Hero ─────────────────────────────────────────────────────────────── */}
      <section className="relative z-10 max-w-6xl mx-auto px-6 pt-24 pb-20 text-center">
        {/* Badge */}
        <div className="inline-flex items-center gap-2 bg-violet-600/10 border border-violet-500/25 text-violet-400 text-xs font-semibold px-4 py-2 rounded-full mb-8 tracking-wide uppercase">
          <span className="w-1.5 h-1.5 rounded-full bg-violet-400 animate-pulse" />
          AI-Powered B2B Lead Discovery · Phase 6 Complete
        </div>

        {/* Headline */}
        <h1 className="text-5xl sm:text-7xl font-black tracking-tight leading-[1.05] mb-6">
          Find the right{" "}
          <span className="text-transparent bg-clip-text bg-gradient-to-r from-violet-400 via-purple-400 to-blue-400">
            B2B leads
          </span>
          <br />
          across India — with AI
        </h1>

        {/* Subheadline */}
        <p className="text-slate-400 text-lg sm:text-xl max-w-2xl mx-auto leading-relaxed mb-10">
          LeadIQ discovers, profiles, and enriches local Indian businesses matching your
          ideal client. From Google Places to AI-powered website analysis — all automated.
        </p>

        {/* CTAs */}
        <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
          <Link
            href="/signup"
            id="hero-get-started-button"
            className="group flex items-center gap-2.5 bg-violet-600 hover:bg-violet-500 text-white font-bold px-8 py-4 rounded-xl text-base transition-all duration-200 shadow-2xl shadow-violet-500/30 hover:shadow-violet-500/50 hover:-translate-y-0.5"
          >
            Start discovering leads
            <span className="group-hover:translate-x-1 transition-transform">
              <IconArrowRight />
            </span>
          </Link>
          <Link
            href="/login"
            id="hero-login-button"
            className="flex items-center gap-2 bg-slate-800/60 hover:bg-slate-700/60 text-slate-300 hover:text-white font-medium px-8 py-4 rounded-xl text-base border border-slate-700/60 hover:border-slate-600 transition-all duration-200"
          >
            Sign in to dashboard
          </Link>
        </div>

        {/* Trust line */}
        <p className="mt-8 text-xs text-slate-600">
          No credit card required · Works with Google Places, Tavily Search & Supabase
        </p>
      </section>

      {/* ── Stats strip ──────────────────────────────────────────────────────── */}
      <section className="relative z-10 border-y border-slate-800/50 bg-slate-900/30 py-12">
        <div className="max-w-4xl mx-auto px-6 grid grid-cols-2 sm:grid-cols-4 gap-8">
          <StatCard value="6" label="Phases complete" />
          <StatCard value="139" label="Tests passing" />
          <StatCard value="3" label="Lead sources" />
          <StatCard value="100" label="Max quality score" />
        </div>
      </section>

      {/* ── Features ─────────────────────────────────────────────────────────── */}
      <section id="features" className="relative z-10 max-w-6xl mx-auto px-6 py-24">
        <div className="text-center mb-14">
          <h2 className="text-3xl sm:text-4xl font-bold text-white mb-3">
            Everything you need to fill your pipeline
          </h2>
          <p className="text-slate-400 max-w-xl mx-auto text-base">
            Built from the ground up for Indian B2B sales teams who sell to local businesses.
          </p>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          <FeatureCard
            icon={<IconMapPin />}
            title="Local Lead Discovery"
            description="Search Google Places and Tavily for businesses matching your ideal client profile in any Indian city or region."
            badge="Live"
          />
          <FeatureCard
            icon={<IconBrain />}
            title="AI Business Profiling"
            description="Describe your business once. Our AI generates structured search queries, keywords, and market insights automatically."
            badge="AI"
          />
          <FeatureCard
            icon={<IconGlobe />}
            title="Deep Website Analysis"
            description="Multi-page scraping of each lead's website — homepage, about, and contact pages — to extract services, social links, and trust signals."
          />
          <FeatureCard
            icon={<IconShield />}
            title="Quality Scoring"
            description="Every lead is scored 0–100 on 8 quality signals: SSL, mobile-friendliness, phone visibility, contact page, social presence, and more."
          />
          <FeatureCard
            icon={<IconZap />}
            title="Background Processing"
            description="Searches run fully in the background via Redis/RQ workers. Start a search and come back when it's done — no waiting around."
          />
          <FeatureCard
            icon={<IconChart />}
            title="Structured Lead Data"
            description="Every discovered lead is stored with name, location, website, phone, email, services, and enrichment metadata — ready for CRM export."
          />
        </div>
      </section>

      {/* ── How it works ─────────────────────────────────────────────────────── */}
      <section id="how-it-works" className="relative z-10 max-w-6xl mx-auto px-6 py-16">
        <div className="grid lg:grid-cols-2 gap-16 items-start">

          {/* Left — text */}
          <div>
            <div className="inline-block bg-violet-600/15 text-violet-400 text-xs font-bold uppercase tracking-widest px-3 py-1.5 rounded-full border border-violet-500/25 mb-5">
              How it works
            </div>
            <h2 className="text-3xl sm:text-4xl font-bold text-white mb-4">
              6-stage automated pipeline
            </h2>
            <p className="text-slate-400 leading-relaxed mb-10">
              From clicking "Start Discovery" to a fully enriched lead list — the entire
              pipeline runs automatically in the background.
            </p>

            <div className="space-y-0">
              <PipelineStep step="1" label="AI generates search queries" description="Your business profile is sent to our AI, which produces optimised Google and Tavily search terms for your target location." />
              <PipelineStep step="2" label="Multi-source lead collection" description="Google Places and Tavily Search are queried in parallel. Raw candidates are stored with source attribution." />
              <PipelineStep step="3" label="Website analysis & AI extraction" description="Each lead's website is scraped across multiple pages. Our AI extracts services, social links, and rich descriptions." />
              <PipelineStep step="4" label="Deduplication (Phase 7)" description="Duplicate businesses from different sources are merged. Only unique leads survive." />
              <PipelineStep step="5" label="Lead scoring (Phase 8)" description="Each lead is ranked by match quality against your ideal client profile." />
              <PipelineStep step="6" label="Report generation (Phase 10)" description="A final AI-written summary with top lead insights is generated and exportable." isLast />
            </div>
          </div>

          {/* Right — status card preview */}
          <div className="lg:sticky lg:top-24">
            <div className="bg-slate-900/70 backdrop-blur-xl border border-slate-800/60 rounded-2xl p-6 shadow-2xl">
              <div className="flex items-center justify-between mb-6">
                <h3 className="text-white font-semibold">Live Discovery Progress</h3>
                <span className="flex items-center gap-1.5 text-xs text-violet-400">
                  <span className="w-1.5 h-1.5 rounded-full bg-violet-400 animate-pulse" />
                  Running
                </span>
              </div>

              {/* Mock pipeline */}
              <div className="space-y-3 mb-6">
                {[
                  { label: "Generating search queries", done: true },
                  { label: "Searching public sources", done: true },
                  { label: "Extracting business data", active: true },
                  { label: "Removing duplicates", pending: true },
                  { label: "Ranking leads", pending: true },
                  { label: "Preparing report", pending: true },
                ].map(({ label, done, active, pending }) => (
                  <div key={label} className="flex items-center gap-3">
                    <div className={`w-6 h-6 rounded-full flex items-center justify-center shrink-0 ${
                      done ? "bg-emerald-500/20 border border-emerald-500/40 text-emerald-400"
                      : active ? "bg-violet-500/20 border border-violet-500/50"
                      : "bg-slate-800 border border-slate-700"
                    }`}>
                      {done && <IconCheck />}
                      {active && (
                        <svg className="w-3 h-3 text-violet-400 animate-spin" fill="none" viewBox="0 0 24 24">
                          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                        </svg>
                      )}
                      {pending && <div className="w-1.5 h-1.5 rounded-full bg-slate-600" />}
                    </div>
                    <span className={`text-sm ${done ? "text-emerald-400" : active ? "text-white" : "text-slate-600"}`}>
                      {label}
                    </span>
                  </div>
                ))}
              </div>

              {/* Mock counters */}
              <div className="grid grid-cols-3 gap-3 border-t border-slate-800/60 pt-5">
                {[
                  { label: "Raw Leads", value: "47" },
                  { label: "Qualified", value: "0" },
                  { label: "Dupes Removed", value: "0" },
                ].map(({ label, value }) => (
                  <div key={label} className="bg-slate-800/40 rounded-xl p-3 text-center border border-slate-700/40">
                    <p className="text-2xl font-bold text-white">{value}</p>
                    <p className="text-xs text-slate-500 mt-0.5">{label}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ── What you get ─────────────────────────────────────────────────────── */}
      <section className="relative z-10 max-w-6xl mx-auto px-6 py-16">
        <div className="bg-gradient-to-br from-slate-900/80 to-slate-900/40 border border-slate-800/60 rounded-3xl p-10">
          <h2 className="text-2xl sm:text-3xl font-bold text-white mb-8">
            What you get for every discovered lead
          </h2>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-x-8 gap-y-4">
            {[
              "Business name & location",
              "Website URL",
              "Phone number (API-sourced only)",
              "Email address",
              "Services offered (AI extracted)",
              "Social media links",
              "Website quality score (0–100)",
              "SSL & mobile-friendly signals",
              "Contact & About page found",
              "AI-written business description",
              "Business category",
              "Source attribution (Places / Tavily)",
            ].map((item) => (
              <div key={item} className="flex items-start gap-3">
                <span className="text-emerald-400 mt-0.5 shrink-0"><IconCheck /></span>
                <span className="text-slate-300 text-sm">{item}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── CTA section ──────────────────────────────────────────────────────── */}
      <section className="relative z-10 max-w-6xl mx-auto px-6 py-24 text-center">
        <div className="relative bg-gradient-to-br from-violet-600/20 via-purple-600/10 to-slate-900/50 border border-violet-500/20 rounded-3xl px-8 py-16 overflow-hidden">
          {/* Glow */}
          <div className="absolute inset-0 pointer-events-none">
            <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[500px] h-[300px] bg-violet-600/15 rounded-full blur-[80px]" />
          </div>

          <div className="relative">
            <h2 className="text-4xl sm:text-5xl font-black text-white mb-4 tracking-tight">
              Ready to find your next 50 clients?
            </h2>
            <p className="text-slate-400 text-lg max-w-xl mx-auto mb-10">
              Create your business profile in 3 minutes. Our AI handles the rest.
            </p>

            <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
              <Link
                href="/signup"
                id="cta-signup-button"
                className="group flex items-center gap-2.5 bg-white hover:bg-slate-100 text-slate-900 font-bold px-8 py-4 rounded-xl text-base transition-all duration-200 shadow-2xl"
              >
                Create your free account
                <span className="group-hover:translate-x-1 transition-transform">
                  <IconArrowRight />
                </span>
              </Link>
              <Link
                href="/login"
                id="cta-login-button"
                className="text-slate-400 hover:text-white text-sm font-medium transition-colors"
              >
                Already have an account? Sign in →
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* ── Footer ───────────────────────────────────────────────────────────── */}
      <footer className="relative z-10 border-t border-slate-800/50 py-10">
        <div className="max-w-6xl mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="w-6 h-6 rounded bg-violet-600 flex items-center justify-center">
              <svg className="w-3.5 h-3.5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
                <path strokeLinecap="round" strokeLinejoin="round" d="M15 11a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>
            </div>
            <span className="text-slate-400 text-sm font-medium">
              Lead<span className="text-violet-400">IQ</span> — AI-Powered B2B Lead Intelligence
            </span>
          </div>
          <div className="flex items-center gap-6 text-xs text-slate-600">
            <span>Phase 6 of 12 complete</span>
            <span>·</span>
            <span>139 tests passing</span>
            <span>·</span>
            <span>Built with Next.js + FastAPI</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
