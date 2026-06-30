import Link from "next/link";

const FEATURES = [
  {
    index: "01",
    title: "Define Target",
    description:
      "Describe your product, market, location, and ideal clients so the search starts with business context.",
  },
  {
    index: "02",
    title: "Smart Routing",
    description:
      "The engine chooses Google, Tavily, JustDial, IndiaMART, startup, or forum sources based on the profile.",
  },
  {
    index: "03",
    title: "Evidence Review",
    description:
      "Review FitScore, source trust, enrichment evidence, conflicts, and export-ready results.",
  },
];

const PIPELINE = [
  ["Profile", "Tell the engine your offer and target market."],
  ["Source Router", "Detect whether to search local businesses, suppliers, startups, or market signals."],
  ["Multi-source Discovery", "Use Google, Tavily, JustDial, IndiaMART, startup sources, and forum signals where relevant."],
  ["Enrichment & Trust", "Analyze websites, contact pages, source matching, conflicts, and source confidence."],
  ["Ranked Results", "Review FitScore, match reason, suggested action, Ask AI, and export."],
];

function Brand() {
  return (
    <div className="flex items-center gap-3">
      <span className="brand-mark">bd</span>
      <div className="leading-tight">
        <p className="font-black tracking-[-0.04em] text-[#253237]">B2B Discovery</p>
        <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-[#253237]/55">Engine</p>
      </div>
    </div>
  );
}

function PipelinePreviewCard() {
  return (
    <div className="panel relative overflow-hidden p-6 md:p-7">
      <div className="flex flex-col gap-4 border-b border-[#769FCD]/35 pb-5">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.22em] text-[#253237]/55">Discovery Pipeline</p>
          <h3 className="mt-1 text-2xl font-black tracking-[-0.05em] text-[#253237]">From profile to verified lead intelligence.</h3>
        </div>
        <div className="flex flex-wrap gap-2">
          {["Dynamic", "Source-aware", "Evidence-based"].map((badge) => (
            <span key={badge} className="chip-muted">{badge}</span>
          ))}
        </div>
      </div>

      <div className="mt-6 space-y-3">
        {PIPELINE.map(([title, description], index) => (
          <div key={title} className="grid grid-cols-[2.2rem_1fr] gap-4 rounded-2xl border border-[#769FCD]/35 bg-[#F7FBFC]/68 p-4">
            <span className="mono-pill">{index + 1}</span>
            <div className="min-w-0">
              <p className="text-sm font-black text-[#253237]">{title}</p>
              <p className="mt-1 text-xs font-semibold leading-5 text-[#253237]/62">{description}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function HomePage() {
  return (
    <div className="app-canvas overflow-x-hidden">
      <header className="app-header">
        <div className="mx-auto flex h-20 max-w-6xl items-center justify-between px-5 sm:px-6">
          <Brand />
          <nav className="hidden items-center gap-8 text-sm font-bold text-[#253237]/65 md:flex">
            <a href="#pipeline" className="hover:text-[#253237]">How it works</a>
            <a href="#sources" className="hover:text-[#253237]">Sources</a>
          </nav>
          <div className="flex items-center gap-3">
            <Link href="/login" id="nav-login-button" className="rounded-full px-4 py-2 text-sm font800 font-bold text-[#253237] hover:bg-[#769FCD]/18">
              Sign in
            </Link>
            <Link href="/signup" id="nav-signup-button" className="btn-primary px-5 py-2.5 text-sm">
              Get started
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-16 sm:px-6 md:grid-cols-[1.08fr_0.92fr] md:py-24">
          <div>
            <span className="kicker">Built for focused B2B discovery</span>
            <h1 className="mt-7 max-w-3xl text-5xl font-black leading-[0.95] tracking-[-0.075em] text-[#253237] sm:text-6xl lg:text-7xl">
              Find the right B2B leads with a source-aware discovery engine.
            </h1>
            <p className="mt-7 max-w-2xl text-lg leading-8 text-[#253237]/68">
              Create a business profile, let the engine choose the right discovery sources, and review ranked leads with trust signals, enrichment evidence, and export-ready contact data.
            </p>
            <div className="mt-9 flex flex-col gap-3 sm:flex-row">
              <Link href="/signup" id="hero-signup-button" className="btn-primary px-7 py-4 text-base">
                Create business profile
                <span aria-hidden="true">→</span>
              </Link>
              <a href="#pipeline" id="hero-how-it-works-button" className="btn-secondary px-7 py-4 text-base">View how it works</a>
            </div>
            <div className="mt-10 grid max-w-xl grid-cols-3 gap-3">
              {[
                ["Define Target", "profile"],
                ["Smart Routing", "sources"],
                ["Evidence Review", "results"],
              ].map(([top, bottom]) => (
                <div key={top} className="rounded-2xl border border-[#769FCD]/35 bg-[#F7FBFC]/60 p-4">
                  <p className="text-sm font-black text-[#253237]">{top}</p>
                  <p className="mt-1 text-xs font-bold uppercase tracking-[0.18em] text-[#253237]/45">{bottom}</p>
                </div>
              ))}
            </div>
          </div>
          <PipelinePreviewCard />
        </section>

        <section id="pipeline" className="mx-auto max-w-6xl px-5 py-10 sm:px-6">
          <div className="mb-8 flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div>
              <span className="kicker">How it works</span>
              <h2 className="mt-4 text-3xl font-black tracking-[-0.055em] text-[#253237] sm:text-4xl">
                A source-aware workflow, not a keyword scraper.
              </h2>
            </div>
            <p className="max-w-md text-sm leading-6 text-[#253237]/62">
              The profile drives routing, discovery, enrichment, trust scoring, and the final ranked lead review.
            </p>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            {FEATURES.map((feature) => (
              <article key={feature.index} className="panel-soft p-6 transition-transform duration-200 hover:-translate-y-1">
                <p className="text-sm font-black text-[#769FCD]">{feature.index}</p>
                <h3 className="mt-5 text-xl font-black tracking-[-0.035em] text-[#253237]">{feature.title}</h3>
                <p className="mt-3 text-sm leading-6 text-[#253237]/65">{feature.description}</p>
              </article>
            ))}
          </div>
        </section>

        <section id="sources" className="mx-auto max-w-6xl px-5 py-16 sm:px-6 md:py-24">
          <div className="panel p-6 sm:p-8 md:p-10">
            <div className="grid gap-8 lg:grid-cols-[0.8fr_1.2fr] lg:items-center">
              <div>
                <span className="kicker">Sources</span>
                <h2 className="mt-5 text-3xl font-black tracking-[-0.055em] text-[#253237] sm:text-4xl">
                  The Source Router chooses the right discovery path.
                </h2>
                <p className="mt-4 text-sm leading-7 text-[#253237]/65">
                  Local services, suppliers, manufacturers, startups, and market signals do not need the same source mix. The backend router decides what runs.
                </p>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                {["Google Places", "Tavily", "JustDial", "IndiaMART", "Startup sources", "Forum signals"].map((item, index) => (
                  <div key={item} className="flex items-center gap-4 rounded-2xl border border-[#769FCD]/40 bg-[#F7FBFC]/70 p-4">
                    <span className="mono-pill">{index + 1}</span>
                    <p className="text-sm font-black text-[#253237]">{item}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-5 pb-20 sm:px-6">
          <div className="rounded-[2rem] bg-[#253237] px-6 py-12 text-center text-[#F7FBFC] sm:px-10 md:py-16">
            <p className="text-xs font-bold uppercase tracking-[0.24em] text-[#F7FBFC]/58">Ready to use your backend with a better face?</p>
            <h2 className="mx-auto mt-4 max-w-2xl text-4xl font-black leading-tight tracking-[-0.06em] sm:text-5xl">
              Start with a profile, then let the router choose the pipeline.
            </h2>
            <div className="mt-8 flex justify-center">
              <Link href="/signup" id="cta-signup-button" className="rounded-full bg-[#F7FBFC] px-7 py-4 text-sm font-black text-[#253237] transition-transform hover:-translate-y-0.5">
                Create your account →
              </Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-[#769FCD]/30 py-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-5 text-sm font-semibold text-[#253237]/55 sm:flex-row sm:px-6">
          <Brand />
          <p>Refined interface for the B2B Discovery Engine.</p>
        </div>
      </footer>
    </div>
  );
}
