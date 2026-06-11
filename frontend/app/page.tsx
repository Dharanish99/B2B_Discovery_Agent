import Link from "next/link";

const FEATURES = [
  {
    index: "01",
    title: "Profile-led discovery",
    description:
      "The search starts from your services, ideal customers, industries, exclusions, and target location instead of a generic keyword box.",
  },
  {
    index: "02",
    title: "Readable enrichment",
    description:
      "Lead context is shown in plain business language so the dashboard feels useful to sales users, not just technically impressive.",
  },
  {
    index: "03",
    title: "Decision-first results",
    description:
      "Scores, labels, match reasons, and suggested actions are laid out to help you decide who deserves attention first.",
  },
];

const PIPELINE = [
  "Business profile",
  "Search terms",
  "Source collection",
  "Website reading",
  "Deduplication",
  "Lead ranking",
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

function BlueprintCard() {
  return (
    <div className="panel relative overflow-hidden p-6 md:p-7">
      <div className="absolute inset-x-0 top-0 h-24 bg-[#769FCD]/20" />
      <div className="relative flex items-center justify-between gap-4 border-b border-[#769FCD]/35 pb-5">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.22em] text-[#253237]/55">Discovery board</p>
          <h3 className="mt-1 text-2xl font-black tracking-[-0.05em] text-[#253237]">Coimbatore SMEs</h3>
        </div>
        <span className="rounded-full bg-[#253237] px-3 py-1 text-xs font-black text-[#F7FBFC]">Live</span>
      </div>

      <div className="relative mt-6 grid gap-3">
        {[
          ["Raw candidates", "128"],
          ["Qualified", "54"],
          ["Top priority", "18"],
        ].map(([label, value]) => (
          <div key={label} className="grid grid-cols-[1fr_auto] items-center gap-4 rounded-2xl border border-[#769FCD]/40 bg-[#F7FBFC]/70 p-4">
            <div>
              <p className="text-sm font800 font-bold text-[#253237]">{label}</p>
              <div className="mt-3 h-2 overflow-hidden rounded-full bg-[#769FCD]/20">
                <div className="h-full rounded-full bg-[#769FCD]" style={{ width: `${34 + Number(value) / 2}%` }} />
              </div>
            </div>
            <p className="text-3xl font-black tabular-nums tracking-[-0.06em] text-[#253237]">{value}</p>
          </div>
        ))}
      </div>

      <div className="relative mt-6 rounded-2xl bg-[#253237] p-5 text-[#F7FBFC]">
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#F7FBFC]/65">Recommended next action</p>
        <p className="mt-2 text-sm leading-relaxed text-[#F7FBFC]/90">
          Start with companies that have a website, visible contact route, and a close service match.
        </p>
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
            <a href="#features" className="hover:text-[#253237]">Design</a>
            <a href="#pipeline" className="hover:text-[#253237]">Flow</a>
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
              Find useful local business leads without turning the UI into a control room.
            </h1>
            <p className="mt-7 max-w-2xl text-lg leading-8 text-[#253237]/68">
              A calmer, more refined workspace for creating a business profile, running lead discovery, and reviewing qualified results from your existing backend pipeline.
            </p>
            <div className="mt-9 flex flex-col gap-3 sm:flex-row">
              <Link href="/signup" id="hero-signup-button" className="btn-primary px-7 py-4 text-base">
                Create business profile
                <span aria-hidden="true">→</span>
              </Link>
              <Link href="/login" id="hero-login-button" className="btn-secondary px-7 py-4 text-base">
                Open dashboard
              </Link>
            </div>
            <div className="mt-10 grid max-w-xl grid-cols-3 gap-3">
              {[
                ["Profile", "input"],
                ["Discovery", "run"],
                ["Results", "review"],
              ].map(([top, bottom]) => (
                <div key={top} className="rounded-2xl border border-[#769FCD]/35 bg-[#F7FBFC]/60 p-4">
                  <p className="text-sm font-black text-[#253237]">{top}</p>
                  <p className="mt-1 text-xs font-bold uppercase tracking-[0.18em] text-[#253237]/45">{bottom}</p>
                </div>
              ))}
            </div>
          </div>
          <BlueprintCard />
        </section>

        <section id="features" className="mx-auto max-w-6xl px-5 py-10 sm:px-6">
          <div className="mb-8 flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div>
              <span className="kicker">UI direction</span>
              <h2 className="mt-4 text-3xl font-black tracking-[-0.055em] text-[#253237] sm:text-4xl">
                Plain backend test screens, refined into a product surface.
              </h2>
            </div>
            <p className="max-w-md text-sm leading-6 text-[#253237]/62">
              The interface now uses one font family and a tight three-colour system, while keeping your original routes and API contracts intact.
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

        <section id="pipeline" className="mx-auto max-w-6xl px-5 py-16 sm:px-6 md:py-24">
          <div className="panel p-6 sm:p-8 md:p-10">
            <div className="grid gap-8 lg:grid-cols-[0.8fr_1.2fr] lg:items-center">
              <div>
                <span className="kicker">Process</span>
                <h2 className="mt-5 text-3xl font-black tracking-[-0.055em] text-[#253237] sm:text-4xl">
                  A discovery pipeline that reads like a checklist.
                </h2>
                <p className="mt-4 text-sm leading-7 text-[#253237]/65">
                  Users see where they are in the process without seeing implementation-heavy language, worker names, or test-status copy.
                </p>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                {PIPELINE.map((item, index) => (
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
              Start with a profile, then let the pipeline do the work.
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
