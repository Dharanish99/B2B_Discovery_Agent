"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useBusinessProfile } from "@/hooks/useBusinessProfile";
import type { BusinessProfileResponse, AIProfileOutput, EnrichmentSuggestions } from "@/hooks/useBusinessProfile";
import { supabase } from "@/lib/supabase";
import { createSearch } from "@/lib/api/searches";

// ── Sub-components ────────────────────────────────────────────────────────────

function TagChip({ label, variant = "default" }: { label: string; variant?: "default" | "keyword" | "excluded" | "added" }) {
  const styles = {
    default:  "bg-slate-700/60 text-slate-300 border-slate-600/40",
    keyword:  "bg-violet-600/20 text-violet-300 border-violet-500/30",
    excluded: "bg-slate-800/60 text-slate-500 border-slate-700/40 line-through",
    added:    "bg-emerald-600/15 text-emerald-400 border-emerald-500/30",
  };
  return (
    <span className={`inline-block text-xs rounded-full px-3 py-1 border ${styles[variant]}`}>
      {label}
    </span>
  );
}

function SkeletonCard() {
  return (
    <div className="bg-slate-900/60 border border-slate-800/60 rounded-2xl p-6 space-y-4 animate-pulse">
      <div className="h-4 bg-slate-800 rounded w-1/3" />
      <div className="h-3 bg-slate-800 rounded w-full" />
      <div className="h-3 bg-slate-800 rounded w-4/5" />
      <div className="flex gap-2 mt-2">
        {[1, 2, 3].map((i) => <div key={i} className="h-6 w-20 bg-slate-800 rounded-full" />)}
      </div>
    </div>
  );
}

// ── AI Enrichment Panel ───────────────────────────────────────────────────────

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

  // When a toggle changes, fire PATCH immediately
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
    <div className="bg-gradient-to-br from-emerald-950/30 to-slate-900/60 backdrop-blur-xl border border-emerald-500/20 rounded-2xl p-6 space-y-5">
      {/* Header */}
      <div className="flex items-center gap-3">
        <div className="w-8 h-8 rounded-lg bg-emerald-600/20 border border-emerald-500/30 flex items-center justify-center shrink-0">
          <svg className="w-4 h-4 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
          </svg>
        </div>
        <div className="flex-1">
          <h2 className="text-base font-semibold text-white">AI Enrichment Applied</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            The AI expanded your profile with additional targeting intelligence. Toggle each section to accept or reject.
          </p>
        </div>
        {saving && <span className="text-xs text-slate-500 animate-pulse">Saving…</span>}
        {saved  && <span className="text-xs text-emerald-400">✓ Saved</span>}
      </div>

      {/* Section: Added Industries */}
      {enrichment.added_industries.length > 0 && (
        <EnrichmentSection
          id="enrichment-industries"
          title="Industries added by AI"
          note="These adjacent industries were added based on your services"
          items={enrichment.added_industries}
          chipVariant="added"
          accepted={acceptIndustries}
          onToggle={(v) => handleToggle("industries", v)}
        />
      )}

      {/* Section: Added Keywords */}
      {enrichment.added_keywords.length > 0 && (
        <EnrichmentSection
          id="enrichment-keywords"
          title="Keywords added by AI"
          note="These keywords help find relevant leads in the discovery phase"
          items={enrichment.added_keywords}
          chipVariant="keyword"
          accepted={acceptKeywords}
          onToggle={(v) => handleToggle("keywords", v)}
        />
      )}

      {/* Section: Suggested Exclusions */}
      {enrichment.added_exclusions.length > 0 && (
        <EnrichmentSection
          id="enrichment-exclusions"
          title="Suggested exclusions"
          note="These will filter out irrelevant results during qualification"
          items={enrichment.added_exclusions}
          chipVariant="excluded"
          accepted={acceptExclusions}
          onToggle={(v) => handleToggle("exclusions", v)}
        />
      )}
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
    <div className={`rounded-xl border p-4 transition-all duration-200 ${
      accepted
        ? "border-emerald-500/20 bg-slate-900/40"
        : "border-slate-700/40 bg-slate-900/20 opacity-60"
    }`}>
      <div className="flex items-start justify-between gap-3 mb-3">
        <div>
          <p className="text-sm font-medium text-white">{title}</p>
          <p className="text-xs text-slate-500 mt-0.5">{note}</p>
        </div>
        {/* Accept All toggle */}
        <button
          id={id}
          type="button"
          onClick={() => onToggle(!accepted)}
          className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors focus:outline-none focus:ring-2 focus:ring-emerald-500/40 ${
            accepted ? "bg-emerald-600" : "bg-slate-700"
          }`}
          aria-checked={accepted}
          role="switch"
          aria-label={`Accept ${title}`}
        >
          <span className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
            accepted ? "translate-x-6" : "translate-x-1"
          }`} />
        </button>
      </div>
      <div className="flex flex-wrap gap-2">
        {items.map((item, i) => (
          <TagChip key={i} label={item} variant={chipVariant} />
        ))}
      </div>
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function ProfilePreviewPage() {
  const params = useParams();
  const router = useRouter();
  const { getProfile } = useBusinessProfile();
  const profileId = params.id as string;

  const [profile, setProfile] = useState<BusinessProfileResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [startingSearch, setStartingSearch] = useState(false);

  // Enrichment suggestions loaded from sessionStorage (set by new profile form)
  const [enrichmentSuggestions, setEnrichmentSuggestions] = useState<EnrichmentSuggestions | null>(null);

  useEffect(() => {
    if (!profileId) return;

    // Try to load enrichment suggestions from sessionStorage
    try {
      const stored = sessionStorage.getItem(`enrichment_${profileId}`);
      if (stored) {
        setEnrichmentSuggestions(JSON.parse(stored));
      }
    } catch {
      // sessionStorage not available or parse failed — no enrichment panel shown
    }

    getProfile(profileId)
      .then(setProfile)
      .catch((err: Error) => {
        if (err.message === "UNAUTHORIZED") {
          router.replace("/login");
        } else {
          setError(err.message);
        }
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
      const result = await createSearch({ business_profile_id: profileId });
      // Clear enrichment suggestions from sessionStorage — no longer needed
      sessionStorage.removeItem(`enrichment_${profileId}`);
      router.push(`/searches/${result.search_id}/progress`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to start search. Please try again.");
      setStartingSearch(false);
    }
  }

  const ai = profile?.ai_profile_json as AIProfileOutput | null;

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-950 via-slate-900 to-slate-950">
      {/* Header */}
      <header className="border-b border-slate-800/60 bg-slate-950/80 backdrop-blur-xl sticky top-0 z-10">
        <div className="max-w-3xl mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-violet-600 flex items-center justify-center">
              <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
              </svg>
            </div>
            <span className="text-white font-semibold text-sm">Lead Intelligence</span>
          </div>
          <button onClick={handleSignOut} className="text-slate-400 hover:text-white text-sm transition-colors">
            Sign out
          </button>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-4 py-12">
        {/* Step indicator */}
        <div className="mb-10">
          <span className="inline-block bg-emerald-600/20 text-emerald-400 text-xs font-semibold px-3 py-1 rounded-full border border-emerald-500/30 mb-4">
            Step 2 of 2 — AI Profile Ready
          </span>
          <h1 className="text-3xl font-bold text-white tracking-tight">
            {loading ? "Building your AI profile…" : profile?.business_name ?? "Your AI Profile"}
          </h1>
          <p className="text-slate-400 mt-2">
            Review the AI-generated discovery profile below before starting lead discovery.
          </p>
        </div>

        {/* Error state */}
        {error && (
          <div className="bg-red-500/10 border border-red-500/30 text-red-400 text-sm rounded-lg px-4 py-3 mb-6">
            {error}
          </div>
        )}

        {/* AI not available warning */}
        {!loading && profile && !ai && (
          <div className="bg-amber-500/10 border border-amber-500/30 text-amber-400 text-sm rounded-lg px-4 py-3 mb-6 flex items-start gap-3">
            <svg className="w-5 h-5 shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.962-.833-2.732 0L4.072 16.5c-.77.833.193 2.5 1.732 2.5z" />
            </svg>
            <div>
              <p className="font-medium">AI profile generation is processing or encountered an issue.</p>
              <p className="mt-0.5 text-amber-400/80">You can still proceed to lead discovery, or go back and edit your profile.</p>
            </div>
          </div>
        )}

        {loading ? (
          <div className="space-y-6">
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
          </div>
        ) : (
          <div className="space-y-6">
            {/* AI Profile Card */}
            {ai && (
              <div className="bg-slate-900/60 backdrop-blur-xl border border-slate-800/60 rounded-2xl p-6 space-y-5">
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-lg bg-violet-600/20 border border-violet-500/30 flex items-center justify-center">
                    <svg className="w-4 h-4 text-violet-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
                    </svg>
                  </div>
                  <h2 className="text-base font-semibold text-white">AI Discovery Profile</h2>
                  <span className="ml-auto bg-emerald-600/20 text-emerald-400 text-xs border border-emerald-500/30 px-2 py-0.5 rounded-full">
                    {ai.business_type}
                  </span>
                  {ai.enrichment_applied && (
                    <span className="bg-violet-600/20 text-violet-300 text-xs border border-violet-500/30 px-2 py-0.5 rounded-full">
                      AI Enriched
                    </span>
                  )}
                </div>

                {/* Location */}
                <div>
                  <p className="text-xs text-slate-500 uppercase tracking-wider mb-2">Target Location</p>
                  <p className="text-sm text-slate-200 font-medium">{ai.target_location}</p>
                </div>

                {/* Services */}
                <div>
                  <p className="text-xs text-slate-500 uppercase tracking-wider mb-2">Services Offered</p>
                  <div className="flex flex-wrap gap-2">
                    {ai.services_offered.map((s, i) => <TagChip key={i} label={s} />)}
                  </div>
                </div>

                {/* Target Customers */}
                <div>
                  <p className="text-xs text-slate-500 uppercase tracking-wider mb-2">Target Customer Types</p>
                  <div className="flex flex-wrap gap-2">
                    {ai.target_customer_types.map((t, i) => <TagChip key={i} label={t} />)}
                  </div>
                </div>

                {/* Target Industries */}
                <div>
                  <p className="text-xs text-slate-500 uppercase tracking-wider mb-2">Target Industries</p>
                  <div className="flex flex-wrap gap-2">
                    {ai.target_industries.map((ind, i) => <TagChip key={i} label={ind} />)}
                  </div>
                </div>

                {/* Suggested Keywords */}
                <div>
                  <p className="text-xs text-slate-500 uppercase tracking-wider mb-2">Suggested Search Keywords</p>
                  <div className="flex flex-wrap gap-2">
                    {ai.suggested_keywords.map((kw, i) => <TagChip key={i} label={kw} variant="keyword" />)}
                  </div>
                </div>

                {/* Excluded Keywords */}
                {ai.excluded_keywords.length > 0 && (
                  <div>
                    <p className="text-xs text-slate-500 uppercase tracking-wider mb-2">Excluded Keywords</p>
                    <div className="flex flex-wrap gap-2">
                      {ai.excluded_keywords.map((kw, i) => <TagChip key={i} label={kw} variant="excluded" />)}
                    </div>
                  </div>
                )}

                {/* Ideal Client Summary */}
                {ai.ideal_client_summary && (
                  <div className="bg-slate-800/40 border border-slate-700/40 rounded-xl p-4">
                    <p className="text-xs text-slate-500 uppercase tracking-wider mb-2">Ideal Client Summary</p>
                    <p className="text-sm text-slate-300 leading-relaxed">{ai.ideal_client_summary}</p>
                  </div>
                )}
              </div>
            )}

            {/* AI Enrichment Panel — shown only after first-time profile creation */}
            {enrichmentSuggestions && profile && ai && (
              <EnrichmentPanel
                profileId={profileId}
                enrichment={enrichmentSuggestions}
                originalIndustries={
                  (profile.ai_profile_json?.target_industries ?? [])
                    .filter((x) => !enrichmentSuggestions.added_industries.includes(x))
                }
                originalKeywords={
                  (profile.ai_profile_json?.suggested_keywords ?? [])
                    .filter((x) => !enrichmentSuggestions.added_keywords.includes(x))
                }
                originalExclusions={
                  (profile.ai_profile_json?.excluded_keywords ?? [])
                    .filter((x) => !enrichmentSuggestions.added_exclusions.includes(x))
                }
              />
            )}

            {/* Market Insight Card */}
            {profile?.market_insight && (
              <div className="bg-gradient-to-br from-violet-900/30 to-slate-900/60 backdrop-blur-xl border border-violet-500/20 rounded-2xl p-6">
                <div className="flex items-center gap-3 mb-4">
                  <div className="w-8 h-8 rounded-lg bg-violet-600/30 border border-violet-500/30 flex items-center justify-center">
                    <svg className="w-4 h-4 text-violet-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6" />
                    </svg>
                  </div>
                  <h2 className="text-base font-semibold text-white">Market Insight</h2>
                </div>
                <p className="text-sm text-slate-300 leading-relaxed">{profile.market_insight}</p>
              </div>
            )}

            {/* Action buttons */}
            <div className="flex flex-col sm:flex-row gap-3 pt-2">
              <button
                id="start-discovery-button"
                onClick={handleStartDiscovery}
                disabled={startingSearch}
                className="flex-1 bg-violet-600 hover:bg-violet-500 disabled:opacity-60 disabled:cursor-not-allowed text-white font-semibold rounded-xl py-3.5 text-base transition-all duration-200 flex items-center justify-center gap-2 shadow-lg shadow-violet-500/20"
              >
                {startingSearch ? (
                  <>
                    <svg className="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                    </svg>
                    Starting Discovery&hellip;
                  </>
                ) : (
                  <>
                    <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                    </svg>
                    Start Lead Discovery
                  </>
                )}
              </button>
              <Link
                id="edit-profile-button"
                href="/profile/new"
                className="sm:w-48 bg-slate-800 hover:bg-slate-700 text-slate-300 font-medium rounded-xl py-3.5 text-base transition-all duration-200 flex items-center justify-center gap-2"
              >
                <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                </svg>
                Edit Profile
              </Link>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
