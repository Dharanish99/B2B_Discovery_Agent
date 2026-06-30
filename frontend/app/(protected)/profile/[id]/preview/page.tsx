"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useBusinessProfile } from "@/hooks/useBusinessProfile";
import type { BusinessProfileResponse, AIProfileOutput, EnrichmentSuggestions } from "@/hooks/useBusinessProfile";
import { supabase } from "@/lib/supabase";
import { createSearch, type SearchMode, type ProviderMode } from "@/lib/api/searches";

type PreviewIntent = "local_service_business" | "b2b_supplier_or_manufacturer" | "startup_discovery" | "market_signal_discovery" | "mixed";

// Phase 23: Full Pipeline Test Mode — dev-only option controlled by env var
const ENABLE_FULL_PIPELINE_TEST = process.env.NEXT_PUBLIC_ENABLE_FULL_PIPELINE_TEST_MODE === "true";

function AppBrand() {
  return (
    <div className="flex items-center gap-3">
      <span className="brand-mark">bd</span>
      <span className="text-sm font-black uppercase tracking-[0.16em] text-[#253237]/70">Discovery Engine</span>
    </div>
  );
}

function LoadingDots({ light = false }: { light?: boolean }) {
  return (
    <span className="inline-flex gap-1" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <span key={i} className={`h-1.5 w-1.5 animate-bounce rounded-full ${light ? "bg-[#F7FBFC]" : "bg-[#253237]"}`} style={{ animationDelay: `${i * 120}ms` }} />
      ))}
    </span>
  );
}

function TagChip({ label, variant = "default" }: { label: string; variant?: "default" | "keyword" | "excluded" | "added" }) {
  const className = variant === "excluded" ? "chip-muted line-through" : "chip";
  return <span className={`${className} max-w-full sm:max-w-[18rem]`} title={label}><span className="min-w-0 truncate">{label}</span></span>;
}

const LOCAL_TERMS = ["clinic", "hospital", "doctor", "dentist", "salon", "spa", "restaurant", "agency", "local", "shop", "lab"];
const SUPPLIER_TERMS = ["supplier", "manufacturer", "manufacturing", "factory", "industrial", "vendor", "packaging", "cnc", "fabrication", "automotive", "component", "machinery"];
const STARTUP_TERMS = ["startup", "saas", "fintech", "ai startup", "mvp", "venture", "founder", "product engineering"];
const SIGNAL_TERMS = ["forum", "market demand", "asking for", "complaint", "pain point", "looking for"];

function inferIntent(ai: AIProfileOutput | null, profile: BusinessProfileResponse | null): PreviewIntent {
  const text = [
    ai?.business_type,
    ai?.ideal_client_summary,
    ...(ai?.services_offered ?? profile?.services ?? []),
    ...(ai?.target_customer_types ?? profile?.target_client_types ?? []),
    ...(ai?.target_industries ?? profile?.target_industries ?? []),
    ...(ai?.suggested_keywords ?? []),
  ].filter(Boolean).join(" ").toLowerCase();
  const hits = (terms: string[]) => terms.filter((term) => text.includes(term)).length;
  const scores: Array<[PreviewIntent, number]> = [
    ["market_signal_discovery", hits(SIGNAL_TERMS)],
    ["startup_discovery", hits(STARTUP_TERMS)],
    ["b2b_supplier_or_manufacturer", hits(SUPPLIER_TERMS)],
    ["local_service_business", hits(LOCAL_TERMS)],
  ];
  const [intent, score] = scores.sort((a, b) => b[1] - a[1])[0];
  return score > 0 ? intent : "mixed";
}

function PipelinePreview({ intent, mode }: { intent: PreviewIntent; mode: SearchMode }) {
  const config: Record<PreviewIntent, { label: string; sources: string[]; skipped: string[]; note?: string }> = {
    local_service_business: {
      label: "Local service businesses",
      sources: ["Google Places", "Tavily", "JustDial if enabled"],
      skipped: ["IndiaMART", "Startup sources"],
    },
    b2b_supplier_or_manufacturer: {
      label: "B2B suppliers / manufacturers",
      sources: ["Google Places", "Tavily", "IndiaMART if enabled"],
      skipped: ["JustDial unless local supplier terms exist", "Startup sources"],
    },
    startup_discovery: {
      label: "Startup discovery",
      sources: ["Tavily", "Tracxn / Startup India if configured", "Website enrichment"],
      skipped: ["JustDial", "IndiaMART unless manufacturing startup"],
    },
    market_signal_discovery: {
      label: "Market signals",
      sources: ["Forum intelligence", "Tavily forum search"],
      skipped: ["Directory leads by default"],
      note: "Forum signals are market insights, not verified leads.",
    },
    mixed: {
      label: "Mixed intent",
      sources: ["Google Places", "Tavily", "Router-selected specialist sources"],
      skipped: ["Sources that do not match the final profile"],
    },
  };
  const current = config[intent];

  if (mode === "full_pipeline_test") {
    return (
      <section className="panel-soft p-5 sm:p-6">
        <div className="flex flex-col justify-between gap-3 border-b border-amber-300/50 pb-4 sm:flex-row sm:items-start">
          <div>
            <p className="text-xs font-black uppercase tracking-[0.2em] text-amber-700">Full Pipeline Test</p>
            <h2 className="mt-1 text-xl font-black tracking-[-0.04em] text-[#253237]">All enabled providers</h2>
            <p className="mt-2 text-sm leading-6 text-[#253237]/65">Dynamic source routing is bypassed. Every configured provider runs and records detailed trace events.</p>
          </div>
          <span className="chip bg-amber-100 text-amber-700">Dev Only</span>
        </div>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <div>
            <p className="mb-2 text-xs font-black uppercase tracking-[0.14em] text-[#253237]/45">Attempted sources</p>
            <div className="flex flex-wrap gap-2">
              {["Google Places", "Tavily", "JustDial (if enabled)", "IndiaMART (if enabled)", "Startup sources (if enabled)", "Forum signals (if enabled)"].map((s) => (
                <span key={s} className="chip">{s}</span>
              ))}
            </div>
          </div>
          <div>
            <p className="mb-2 text-xs font-black uppercase tracking-[0.14em] text-[#253237]/45">Skipped if not configured</p>
            <div className="flex flex-wrap gap-2">
              {["Missing API keys", "Disabled feature flags"].map((s) => (
                <span key={s} className="chip-muted">{s}</span>
              ))}
            </div>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="panel-soft p-5 sm:p-6">
      <div className="flex flex-col justify-between gap-3 border-b border-[#769FCD]/35 pb-4 sm:flex-row sm:items-start">
        <div>
          <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/60">Likely pipeline</p>
          <h2 className="mt-1 text-xl font-black tracking-[-0.04em] text-[#253237]">{current.label}</h2>
          <p className="mt-2 text-sm leading-6 text-[#253237]/65">Backend Source Router confirms the final selected and skipped sources after search creation.</p>
        </div>
        <span className="chip">{mode === "deep" ? "Deep Search" : "Normal Search"}</span>
      </div>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <div>
          <p className="mb-2 text-xs font-black uppercase tracking-[0.14em] text-[#253237]/45">Likely sources</p>
          <div className="flex flex-wrap gap-2">{current.sources.map((source) => <span key={source} className="chip">{source}</span>)}</div>
        </div>
        <div>
          <p className="mb-2 text-xs font-black uppercase tracking-[0.14em] text-[#253237]/45">Usually skipped</p>
          <div className="flex flex-wrap gap-2">{current.skipped.map((source) => <span key={source} className="chip-muted">{source}</span>)}</div>
        </div>
      </div>
      {current.note && <p className="mt-4 text-xs font-semibold text-[#253237]/55">{current.note}</p>}
    </section>
  );
}

function SkeletonCard() {
  return (
    <div className="panel animate-pulse p-6">
      <div className="h-4 w-1/3 rounded-full bg-[#769FCD]/28" />
      <div className="mt-5 h-3 rounded-full bg-[#769FCD]/20" />
      <div className="mt-3 h-3 w-4/5 rounded-full bg-[#769FCD]/20" />
      <div className="mt-5 flex gap-2">
        {[1, 2, 3].map((i) => <div key={i} className="h-7 w-20 rounded-full bg-[#769FCD]/20" />)}
      </div>
    </div>
  );
}

interface EnrichmentPanelProps {
  profileId: string;
  enrichment: EnrichmentSuggestions;
  originalIndustries:  string[];
  originalKeywords:    string[];
  originalExclusions:  string[];
}

function EnrichmentPanel({
  profileId,
  enrichment,
  originalIndustries,
  originalKeywords,
  originalExclusions,
}: EnrichmentPanelProps) {
  const { patchProfile } = useBusinessProfile();

  const [acceptIndustries,  setAcceptIndustries]  = useState(true);
  const [acceptKeywords,    setAcceptKeywords]    = useState(true);
  const [acceptExclusions,  setAcceptExclusions]  = useState(true);
  const [saving,            setSaving]            = useState(false);
  const [saved,             setSaved]             = useState(false);

  async function handleToggle(
    field: "industries" | "keywords" | "exclusions",
    accepted: boolean,
  ) {
    const newAcceptIndustries  = field === "industries"  ? accepted : acceptIndustries;
    const newAcceptKeywords    = field === "keywords"    ? accepted : acceptKeywords;
    const newAcceptExclusions  = field === "exclusions"  ? accepted : acceptExclusions;

    if (field === "industries")  setAcceptIndustries(accepted);
    if (field === "keywords")    setAcceptKeywords(accepted);
    if (field === "exclusions")  setAcceptExclusions(accepted);

    setSaving(true);
    setSaved(false);
    try {
      await patchProfile(profileId, {
        target_industries:  newAcceptIndustries
          ? [...originalIndustries, ...enrichment.added_industries]
          : originalIndustries,
        suggested_keywords: newAcceptKeywords
          ? [...originalKeywords, ...enrichment.added_keywords]
          : originalKeywords,
        excluded_keywords:  newAcceptExclusions
          ? [...originalExclusions, ...enrichment.added_exclusions]
          : originalExclusions,
      });
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    } catch (err) {
      console.error("[EnrichmentPanel] patch failed:", err);
    } finally {
      setSaving(false);
    }
  }

  if (
    enrichment.added_industries.length === 0 &&
    enrichment.added_keywords.length === 0 &&
    enrichment.added_exclusions.length === 0
  ) {
    return null;
  }

  return (
    <div className="panel p-5 sm:p-6">
      <div className="flex flex-col gap-3 border-b border-[#769FCD]/35 pb-5 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/60">Profile enrichment</p>
          <h2 className="mt-1 text-xl font-black tracking-[-0.04em] text-[#253237]">AI additions applied</h2>
          <p className="mt-2 text-sm leading-6 text-[#253237]/70">
            Review the extra targeting intelligence and keep only what matches your intent.
          </p>
        </div>
        <div className="text-xs font-black uppercase tracking-[0.16em] text-[#253237]/60">
          {saving && "Saving"}
          {saved && "Saved"}
        </div>
      </div>

      <div className="mt-5 space-y-4">
        {enrichment.added_industries.length > 0 && (
          <EnrichmentSection
            id="enrichment-industries"
            title="Industries added"
            note="Adjacent industries based on your services"
            items={enrichment.added_industries}
            chipVariant="added"
            accepted={acceptIndustries}
            onToggle={(v) => handleToggle("industries", v)}
          />
        )}

        {enrichment.added_keywords.length > 0 && (
          <EnrichmentSection
            id="enrichment-keywords"
            title="Search keywords added"
            note="Additional phrases for discovery"
            items={enrichment.added_keywords}
            chipVariant="keyword"
            accepted={acceptKeywords}
            onToggle={(v) => handleToggle("keywords", v)}
          />
        )}

        {enrichment.added_exclusions.length > 0 && (
          <EnrichmentSection
            id="enrichment-exclusions"
            title="Suggested exclusions"
            note="Terms that can reduce irrelevant matches"
            items={enrichment.added_exclusions}
            chipVariant="excluded"
            accepted={acceptExclusions}
            onToggle={(v) => handleToggle("exclusions", v)}
          />
        )}
      </div>
    </div>
  );
}

interface EnrichmentSectionProps {
  id:          string;
  title:       string;
  note:        string;
  items:       string[];
  chipVariant: "added" | "keyword" | "excluded";
  accepted:    boolean;
  onToggle:    (value: boolean) => void;
}

function EnrichmentSection({
  id, title, note, items, chipVariant, accepted, onToggle,
}: EnrichmentSectionProps) {
  return (
    <div className={`rounded-2xl border p-4 transition-all duration-200 ${accepted ? "border-[#769FCD]/45 bg-[#F7FBFC]/70" : "border-[#253237]/18 bg-[#769FCD]/10 opacity-65"}`}>
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-black text-[#253237]">{title}</p>
          <p className="mt-1 text-xs font-semibold text-[#253237]/60">{note}</p>
        </div>
        <button
          id={id}
          type="button"
          onClick={() => onToggle(!accepted)}
          className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors focus:outline-none focus:ring-4 focus:ring-[#769FCD]/25 ${accepted ? "bg-[#253237]" : "bg-[#769FCD]"}`}
          aria-checked={accepted}
          role="switch"
          aria-label={`Accept ${title}`}
        >
          <span className={`inline-block h-4 w-4 transform rounded-full bg-[#F7FBFC] shadow transition-transform ${accepted ? "translate-x-6" : "translate-x-1"}`} />
        </button>
      </div>
      <div className="flex flex-wrap gap-2">
        {items.map((item, i) => <TagChip key={i} label={item} variant={chipVariant} />)}
      </div>
    </div>
  );
}

function InfoBlock({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="mb-2 text-xs font-black uppercase tracking-[0.2em] text-[#253237]/60">{title}</p>
      {children}
    </div>
  );
}

export default function ProfilePreviewPage() {
  const params = useParams();
  const router = useRouter();
  const { getProfile } = useBusinessProfile();
  const profileId = params.id as string;

  const [profile, setProfile] = useState<BusinessProfileResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [startingSearch, setStartingSearch] = useState(false);
  const [searchMode, setSearchMode] = useState<SearchMode>("normal");
  const [enrichmentSuggestions, setEnrichmentSuggestions] = useState<EnrichmentSuggestions | null>(null);

  useEffect(() => {
    if (!profileId) return;

    try {
      const stored = sessionStorage.getItem(`enrichment_${profileId}`);
      if (stored) {
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setEnrichmentSuggestions(JSON.parse(stored));
      }
      const preferredMode = sessionStorage.getItem("preferred_search_mode");
      if (preferredMode === "normal" || preferredMode === "deep") {
        setSearchMode(preferredMode);
      }
    } catch {
      // sessionStorage not available or parse failed — no enrichment panel shown
    }

    getProfile(profileId)
      .then(setProfile)
      .catch((err: Error) => {
        if (err.message === "UNAUTHORIZED") router.replace("/login");
        else setError(err.message);
      })
      .finally(() => setLoading(false));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profileId]);

  async function handleSignOut() {
    await supabase.auth.signOut();
    router.replace("/login");
  }

  async function handleStartDiscovery() {
    if (!profileId) return;
    setStartingSearch(true);
    setError(null);
    try {
      const providerMode: ProviderMode = searchMode === "full_pipeline_test" ? "all_enabled" : "auto";
      const result = await createSearch({
        business_profile_id: profileId,
        search_mode: searchMode,
        provider_mode: providerMode,
      });
      sessionStorage.removeItem(`enrichment_${profileId}`);
      router.push(`/searches/${result.search_id}/progress`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to start search. Please try again.");
      setStartingSearch(false);
    }
  }

  const ai = profile?.ai_profile_json as AIProfileOutput | null;

  return (
    <div className="app-canvas min-h-screen">
      <header className="app-header">
        <div className="mx-auto flex h-20 max-w-4xl items-center justify-between px-4 sm:px-6">
          <AppBrand />
          <button onClick={handleSignOut} className="rounded-full px-4 py-2 text-sm font-bold text-[#253237]/70 hover:bg-[#769FCD]/18 hover:text-[#253237]">
            Sign out
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-4 py-10 sm:px-6 sm:py-14">
        <div className="mb-9 flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
          <div>
            <span className="kicker">Step 2 of 2</span>
            <h1 className="mt-5 text-4xl font-black leading-tight tracking-[-0.065em] text-[#253237] sm:text-5xl">
              {loading ? "Building your profile" : profile?.business_name ?? "Your discovery profile"}
            </h1>
            <p className="mt-3 max-w-2xl text-sm leading-7 text-[#253237]/70">
              Review the generated discovery profile before starting lead discovery.
            </p>
          </div>
          <Link href="/profile/new" className="btn-secondary px-5 py-3 text-sm">
            Edit profile
          </Link>
        </div>

        {error && <div className="alert-box mb-6">{error}</div>}

        {!loading && profile && !ai && (
          <div className="alert-box mb-6">
            AI profile generation is still processing or encountered an issue. You can still proceed to discovery or edit the profile.
          </div>
        )}

        {loading ? (
          <div className="space-y-5">
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
          </div>
        ) : (
          <div className="space-y-5">
            {ai && (
              <section className="panel p-5 sm:p-6">
                <div className="mb-6 flex flex-col gap-3 border-b border-[#769FCD]/35 pb-5 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/60">Generated profile</p>
                    <h2 className="mt-1 text-2xl font-black tracking-[-0.05em] text-[#253237]">AI Discovery Profile</h2>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <span className="chip">{ai.business_type}</span>
                    {ai.enrichment_applied && <span className="chip-muted">Enriched</span>}
                  </div>
                </div>

                <div className="grid gap-6">
                  <InfoBlock title="Target Location">
                    <p className="text-sm font-bold text-[#253237]">{ai.target_location}</p>
                  </InfoBlock>

                  <InfoBlock title="Services Offered">
                    <div className="flex flex-wrap gap-2">{ai.services_offered.map((s, i) => <TagChip key={i} label={s} />)}</div>
                  </InfoBlock>

                  <InfoBlock title="Target Customer Types">
                    <div className="flex flex-wrap gap-2">{ai.target_customer_types.map((t, i) => <TagChip key={i} label={t} />)}</div>
                  </InfoBlock>

                  <InfoBlock title="Target Industries">
                    <div className="flex flex-wrap gap-2">{ai.target_industries.map((ind, i) => <TagChip key={i} label={ind} />)}</div>
                  </InfoBlock>

                  <InfoBlock title="Suggested Search Keywords">
                    <div className="flex flex-wrap gap-2">{ai.suggested_keywords.map((kw, i) => <TagChip key={i} label={kw} variant="keyword" />)}</div>
                  </InfoBlock>

                  {ai.excluded_keywords.length > 0 && (
                    <InfoBlock title="Excluded Keywords">
                      <div className="flex flex-wrap gap-2">{ai.excluded_keywords.map((kw, i) => <TagChip key={i} label={kw} variant="excluded" />)}</div>
                    </InfoBlock>
                  )}

                  {ai.ideal_client_summary && (
                    <div className="rounded-2xl bg-[#253237] p-5 text-[#F7FBFC]">
                      <p className="mb-2 text-xs font-black uppercase tracking-[0.2em] text-[#F7FBFC]/55">Ideal Client Summary</p>
                      <p className="text-sm leading-7 text-[#F7FBFC]/86">{ai.ideal_client_summary}</p>
                    </div>
                  )}
                </div>
              </section>
            )}

            {enrichmentSuggestions && profile && ai && (
              <EnrichmentPanel
                profileId={profileId}
                enrichment={enrichmentSuggestions}
                originalIndustries={(profile.ai_profile_json?.target_industries ?? []).filter((x) => !enrichmentSuggestions.added_industries.includes(x))}
                originalKeywords={(profile.ai_profile_json?.suggested_keywords ?? []).filter((x) => !enrichmentSuggestions.added_keywords.includes(x))}
                originalExclusions={(profile.ai_profile_json?.excluded_keywords ?? []).filter((x) => !enrichmentSuggestions.added_exclusions.includes(x))}
              />
            )}

            {profile?.market_insight && (
              <section className="panel-soft p-5 sm:p-6">
                <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/60">Market insight</p>
                <p className="mt-3 text-sm leading-7 text-[#253237]/72">{profile.market_insight}</p>
              </section>
            )}

            <PipelinePreview intent={inferIntent(ai, profile)} mode={searchMode} />

            <section className="panel-soft p-4 sm:p-5">
              <p className="text-xs font-black uppercase tracking-[0.18em] text-[#253237]/60">Search mode</p>
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                {([
                  ["normal", "Normal Search", "Balanced discovery from the most relevant sources."],
                  ["deep", "Deep Search", "Adds extra validation depth when enabled by backend capabilities."],
                ] as const).map(([mode, label, note]) => {
                  const active = searchMode === mode;
                  return (
                    <button
                      key={mode}
                      type="button"
                      onClick={() => setSearchMode(mode)}
                      className={`rounded-2xl border p-4 text-left transition-colors ${active ? "border-[#253237] bg-[#253237] text-[#F7FBFC]" : "border-[#769FCD]/40 bg-[#F7FBFC]/70 text-[#253237] hover:border-[#769FCD]"}`}
                      aria-pressed={active}
                    >
                      <span className="block text-sm font-black">{label}</span>
                      <span className={`mt-1 block text-xs font-semibold leading-5 ${active ? "text-[#F7FBFC]/72" : "text-[#253237]/60"}`}>{note}</span>
                    </button>
                  );
                })}
              </div>

              {/* Phase 23: Full Pipeline Test Mode — visible only when ENABLE_FULL_PIPELINE_TEST=true */}
              {ENABLE_FULL_PIPELINE_TEST && (
                <div className="mt-3">
                  <button
                    id="full-pipeline-test-button"
                    type="button"
                    onClick={() => setSearchMode("full_pipeline_test")}
                    className={`w-full rounded-2xl border p-4 text-left transition-colors ${
                      searchMode === "full_pipeline_test"
                        ? "border-amber-500 bg-amber-500/10 text-[#253237]"
                        : "border-amber-400/40 bg-[#F7FBFC]/70 text-[#253237] hover:border-amber-400"
                    }`}
                    aria-pressed={searchMode === "full_pipeline_test"}
                  >
                    <span className="flex items-center gap-2 text-sm font-black">
                      <span className="inline-flex items-center rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-black uppercase tracking-widest text-amber-700">Dev Only</span>
                      Full Pipeline Test
                    </span>
                    <span className="mt-1 block text-xs font-semibold leading-5 text-[#253237]/60">
                      Runs every enabled provider. May consume Apify/API credits.
                    </span>
                  </button>

                  {searchMode === "full_pipeline_test" && (
                    <div className="mt-3 rounded-2xl border border-amber-400/50 bg-amber-50 p-4">
                      <p className="text-xs font-black uppercase tracking-[0.15em] text-amber-700">⚡ Full Pipeline Test Mode Active</p>
                      <p className="mt-2 text-xs leading-5 text-amber-800/80">
                        All enabled + configured providers will run (Google Places, Tavily, JustDial, IndiaMART, Startup sources, Forum signals).
                        Skipped providers will appear in the Backend Trace panel after the search completes.
                        This mode is protected by <code className="font-mono">ALLOW_FULL_PIPELINE_TEST_MODE=true</code> on the backend.
                      </p>
                    </div>
                  )}
                </div>
              )}
            </section>

            <div className="grid gap-3 pt-2 sm:grid-cols-[1fr_12rem]">
              <button id="start-discovery-button" onClick={handleStartDiscovery} disabled={startingSearch} className="btn-primary px-6 py-4 text-base">
                {startingSearch ? <><LoadingDots light /> Starting discovery</> : "Start lead discovery →"}
              </button>
              <Link id="edit-profile-button" href="/profile/new" className="btn-secondary px-6 py-4 text-base">
                Edit
              </Link>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
