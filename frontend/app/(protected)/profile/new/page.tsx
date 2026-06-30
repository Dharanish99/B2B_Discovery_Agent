"use client";

import { useState, KeyboardEvent } from "react";
import { useRouter } from "next/navigation";
import { useBusinessProfile } from "@/hooks/useBusinessProfile";
import { supabase } from "@/lib/supabase";
import type { SearchMode } from "@/lib/api/searches";

type PreviewIntent = "local_service_business" | "b2b_supplier_or_manufacturer" | "startup_discovery" | "market_signal_discovery" | "mixed";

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

function TagInput({
  id,
  label,
  tags,
  onAdd,
  onRemove,
  placeholder,
  required,
}: {
  id: string;
  label: string;
  tags: string[];
  onAdd: (val: string) => void;
  onRemove: (idx: number) => void;
  placeholder?: string;
  required?: boolean;
}) {
  const [input, setInput] = useState("");

  function addTag() {
    const trimmed = input.trim();
    if (trimmed && !tags.includes(trimmed)) {
      onAdd(trimmed);
      setInput("");
    }
  }

  function handleKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      addTag();
    }
  }

  return (
    <div>
      <label htmlFor={id} className="field-label">
        {label} {required && <span className="text-[#769FCD]">*</span>}
      </label>
      {tags.length > 0 && (
        <div className="mb-3 flex flex-wrap gap-2">
          {tags.map((tag, i) => (
            <span key={i} className="chip max-w-full sm:max-w-[18rem]" title={tag}>
              <span className="min-w-0 truncate">{tag}</span>
              <button
                type="button"
                onClick={() => onRemove(i)}
                className="ml-1 shrink-0 rounded-full px-1 font-black text-[#253237]/70 hover:bg-[#253237] hover:text-[#F7FBFC]"
                aria-label={`Remove ${tag}`}
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
      <div className="flex gap-2">
        <input
          id={id}
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKey}
          placeholder={placeholder || "Type and press Enter"}
          className="ui-input flex-1"
        />
        <button type="button" onClick={addTag} className="btn-secondary px-4 py-2.5 text-sm">
          Add
        </button>
      </div>
    </div>
  );
}

const LOCAL_TERMS = ["clinic", "hospital", "doctor", "dentist", "salon", "spa", "restaurant", "agency", "local", "shop", "lab"];
const SUPPLIER_TERMS = ["supplier", "manufacturer", "manufacturing", "factory", "industrial", "vendor", "packaging", "cnc", "fabrication", "automotive", "component", "machinery"];
const STARTUP_TERMS = ["startup", "saas", "fintech", "ai startup", "mvp", "venture", "founder", "product engineering"];
const SIGNAL_TERMS = ["forum", "market demand", "asking for", "complaint", "pain point", "looking for"];

function inferIntent(values: string[]): PreviewIntent {
  const text = values.join(" ").toLowerCase();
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

function PipelinePreview({
  intent,
  hasLocation,
}: {
  intent: PreviewIntent;
  hasLocation: boolean;
}) {
  const config: Record<PreviewIntent, { label: string; sources: string[]; skipped: string[]; note?: string }> = {
    local_service_business: {
      label: "Local service businesses",
      sources: ["Google Places", "Tavily", "JustDial if enabled"],
      skipped: ["IndiaMART", "Startup sources"],
    },
    b2b_supplier_or_manufacturer: {
      label: "B2B suppliers / manufacturers",
      sources: ["Google Places", "Tavily", "IndiaMART if enabled"],
      skipped: ["JustDial unless local distributor terms exist", "Startup sources"],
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
  return (
    <div className="rounded-2xl border border-[#769FCD]/35 bg-[#F7FBFC]/70 p-4">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
        <div>
          <p className="text-xs font-black uppercase tracking-[0.16em] text-[#253237]/50">Likely pipeline</p>
          <p className="mt-1 text-sm font-black text-[#253237]">{current.label}</p>
          <p className="mt-1 text-xs font-semibold leading-5 text-[#253237]/58">Backend Source Router confirms after profile analysis.</p>
        </div>
        {!hasLocation && <span className="chip-muted">Add location to improve routing</span>}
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
    </div>
  );
}

function SearchModeSelector({ value, onChange }: { value: SearchMode; onChange: (mode: SearchMode) => void }) {
  return (
    <div>
      <p className="field-label">Search Mode</p>
      <div className="grid gap-2 sm:grid-cols-2">
        {([
          ["normal", "Normal Search", "Faster search using the most relevant sources for this profile."],
          ["deep", "Deep Search", "Slower, higher-confidence search with extra validation and deeper enrichment."],
        ] as const).map(([mode, title, description]) => {
          const active = value === mode;
          return (
            <button
              key={mode}
              type="button"
              onClick={() => onChange(mode)}
              className={`rounded-2xl border p-4 text-left transition-colors ${active ? "border-[#253237] bg-[#253237] text-[#F7FBFC]" : "border-[#769FCD]/40 bg-[#F7FBFC]/70 text-[#253237] hover:border-[#769FCD]"}`}
              aria-pressed={active}
            >
              <span className="block text-sm font-black">{title}</span>
              <span className={`mt-1 block text-xs font-semibold leading-5 ${active ? "text-[#F7FBFC]/72" : "text-[#253237]/60"}`}>{description}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export default function NewProfilePage() {
  const router = useRouter();
  const { createProfile } = useBusinessProfile();

  const [businessName, setBusinessName] = useState("");
  const [businessDescription, setBusinessDescription] = useState("");
  const [services, setServices] = useState<string[]>([]);
  const [targetClientTypes, setTargetClientTypes] = useState<string[]>([]);
  const [targetIndustries, setTargetIndustries] = useState<string[]>([]);
  const [targetLocation, setTargetLocation] = useState("");
  const [excludedKeywords, setExcludedKeywords] = useState<string[]>([]);
  const [desiredLeadCount, setDesiredLeadCount] = useState(50);
  const [searchMode, setSearchMode] = useState<SearchMode>("normal");

  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  function validate(): string | null {
    if (businessName.trim().length < 2) return "Business name must be at least 2 characters.";
    if (businessDescription.trim().length < 10) return "Business description must be at least 10 characters.";
    if (services.length === 0) return "Add at least one service or product.";
    if (targetClientTypes.length === 0) return "Add at least one ideal client type.";
    if (targetIndustries.length === 0) return "Add at least one target industry.";
    if (targetLocation.trim().length < 2) return "Target location is required.";
    return null;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const validationError = validate();
    if (validationError) {
      setError(validationError);
      return;
    }

    setError(null);
    setLoading(true);

    try {
      sessionStorage.setItem("preferred_search_mode", searchMode);
      const profile = await createProfile({
        business_name: businessName.trim(),
        business_description: businessDescription.trim(),
        services,
        target_client_types: targetClientTypes,
        target_industries: targetIndustries,
        target_location: targetLocation.trim(),
        excluded_keywords: excludedKeywords,
        desired_lead_count: desiredLeadCount,
      });

      if (profile.enrichment_suggestions) {
        sessionStorage.setItem(
          `enrichment_${profile.id}`,
          JSON.stringify(profile.enrichment_suggestions),
        );
      }

      router.push(`/profile/${profile.id}/preview`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create profile. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function handleSignOut() {
    await supabase.auth.signOut();
    router.replace("/login");
  }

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
        <div className="grid gap-8 lg:grid-cols-[0.72fr_1.28fr] lg:items-start">
          <aside className="lg:sticky lg:top-28">
            <span className="kicker">Profile setup</span>
            <h1 className="mt-5 text-4xl font-black leading-tight tracking-[-0.065em] text-[#253237] sm:text-5xl">
              Tell the engine who your best customers are.
            </h1>
            <p className="mt-4 text-sm leading-7 text-[#253237]/70">
              Your profile helps the Source Router decide whether to search local businesses, suppliers, startups, or market signals.
            </p>
            <p className="mt-3 text-xs font-black uppercase tracking-[0.16em] text-[#253237]/45">Business context → Targeting → Discovery</p>
            <div className="mt-7 space-y-3">
              {["Business context", "Targeting details", "Discovery settings"].map((item, i) => (
                <div key={item} className="flex items-center gap-3 rounded-2xl border border-[#769FCD]/35 bg-[#F7FBFC]/60 p-3">
                  <span className="mono-pill">{i + 1}</span>
                  <span className="text-sm font-black text-[#253237]">{item}</span>
                </div>
              ))}
            </div>
          </aside>

          <form onSubmit={handleSubmit} className="space-y-5">
            {error && <div className="alert-box">{error}</div>}

            <section className="panel p-5 sm:p-6">
              <div className="mb-6 flex items-center justify-between gap-4">
                <div>
                  <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/60">Foundation</p>
                  <h2 className="mt-1 text-xl font-black tracking-[-0.04em] text-[#253237]">Basic information</h2>
                </div>
                <span className="text-3xl font-black text-[#769FCD]">01</span>
              </div>

              <div className="space-y-5">
                <div>
                  <label htmlFor="business-name" className="field-label">Business Name <span className="text-[#769FCD]">*</span></label>
                  <input
                    id="business-name"
                    type="text"
                    required
                    value={businessName}
                    onChange={(e) => setBusinessName(e.target.value)}
                    placeholder="e.g. DesignForge CAD Solutions"
                    className="ui-input"
                  />
                </div>

                <div>
                  <label htmlFor="business-description" className="field-label">Business Description <span className="text-[#769FCD]">*</span></label>
                  <textarea
                    id="business-description"
                    required
                    value={businessDescription}
                    onChange={(e) => setBusinessDescription(e.target.value)}
                    placeholder="e.g. CAD software company helping manufacturers create 2D drawings and 3D models"
                    rows={4}
                    className="ui-input resize-none"
                  />
                  <p className="mt-2 text-xs font-semibold text-[#253237]/60">{businessDescription.length} characters · minimum 10</p>
                </div>
              </div>
            </section>

            <section className="panel p-5 sm:p-6">
              <div className="mb-6 flex items-center justify-between gap-4">
                <div>
                  <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/60">Targeting</p>
                  <h2 className="mt-1 text-xl font-black tracking-[-0.04em] text-[#253237]">Services & clients</h2>
                </div>
                <span className="text-3xl font-black text-[#769FCD]">02</span>
              </div>

              <div className="space-y-6">
                <TagInput
                  id="services"
                  label="Services / Products"
                  tags={services}
                  onAdd={(v) => setServices([...services, v])}
                  onRemove={(i) => setServices(services.filter((_, idx) => idx !== i))}
                  placeholder="e.g. CAD software, product design tools, manufacturing drawing automation"
                  required
                />

                <TagInput
                  id="client-types"
                  label="Ideal Client Types"
                  tags={targetClientTypes}
                  onAdd={(v) => setTargetClientTypes([...targetClientTypes, v])}
                  onRemove={(i) => setTargetClientTypes(targetClientTypes.filter((_, idx) => idx !== i))}
                  placeholder="e.g. CNC workshops, fabrication units, automotive component manufacturers"
                  required
                />

                <TagInput
                  id="industries"
                  label="Target Industries"
                  tags={targetIndustries}
                  onAdd={(v) => setTargetIndustries([...targetIndustries, v])}
                  onRemove={(i) => setTargetIndustries(targetIndustries.filter((_, idx) => idx !== i))}
                  placeholder="e.g. manufacturing, industrial equipment, automotive components"
                  required
                />
              </div>
            </section>

            <section className="panel p-5 sm:p-6">
              <div className="mb-6 flex items-center justify-between gap-4">
                <div>
                  <p className="text-xs font-black uppercase tracking-[0.2em] text-[#253237]/60">Scope</p>
                  <h2 className="mt-1 text-xl font-black tracking-[-0.04em] text-[#253237]">Discovery settings</h2>
                </div>
                <span className="text-3xl font-black text-[#769FCD]">03</span>
              </div>

              <div className="space-y-6">
                <div>
                  <label htmlFor="location" className="field-label">Target Location <span className="text-[#769FCD]">*</span></label>
                  <input
                    id="location"
                    type="text"
                    required
                    value={targetLocation}
                    onChange={(e) => setTargetLocation(e.target.value)}
                    placeholder="e.g. Chennai, Tamil Nadu, India"
                    className="ui-input"
                  />
                </div>

                <div>
                  <label htmlFor="lead-count" className="field-label">Desired Lead Count</label>
                  <select
                    id="lead-count"
                    value={desiredLeadCount}
                    onChange={(e) => setDesiredLeadCount(Number(e.target.value))}
                    className="ui-input"
                  >
                    {[25, 50, 100, 150, 200].map((n) => (
                      <option key={n} value={n}>{n} leads</option>
                    ))}
                  </select>
                </div>

                <SearchModeSelector value={searchMode} onChange={setSearchMode} />

                <TagInput
                  id="excluded-keywords"
                  label="Excluded Keywords (optional)"
                  tags={excludedKeywords}
                  onAdd={(v) => setExcludedKeywords([...excludedKeywords, v])}
                  onRemove={(i) => setExcludedKeywords(excludedKeywords.filter((_, idx) => idx !== i))}
                  placeholder="e.g. jobs, training, franchise, institute"
                />

                <PipelinePreview
                  intent={inferIntent([
                    businessDescription,
                    ...services,
                    ...targetClientTypes,
                    ...targetIndustries,
                    ...excludedKeywords,
                  ])}
                  hasLocation={targetLocation.trim().length > 1}
                />
              </div>
            </section>

            <button id="generate-profile-button" type="submit" disabled={loading} className="btn-primary w-full px-6 py-4 text-base">
              {loading ? <><LoadingDots light /> Building profile</> : "Generate discovery profile →"}
            </button>
          </form>
        </div>
      </main>
    </div>
  );
}
