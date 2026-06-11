"use client";

import { useState, KeyboardEvent } from "react";
import { useRouter } from "next/navigation";
import { useBusinessProfile } from "@/hooks/useBusinessProfile";
import { supabase } from "@/lib/supabase";

// ── Tag Input Component ────────────────────────────────────────────────────────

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
    <div className="space-y-2">
      <label htmlFor={id} className="block text-sm font-medium text-slate-300">
        {label} {required && <span className="text-violet-400">*</span>}
      </label>
      {tags.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-2">
          {tags.map((tag, i) => (
            <span
              key={i}
              className="inline-flex items-center gap-1 bg-violet-600/20 text-violet-300 border border-violet-500/30 text-xs rounded-full px-3 py-1"
            >
              {tag}
              <button
                type="button"
                onClick={() => onRemove(i)}
                className="hover:text-white transition-colors ml-1"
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
          className="flex-1 bg-slate-800/60 border border-slate-700/60 text-white placeholder-slate-500 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-violet-500/60 transition-all"
        />
        <button
          type="button"
          onClick={addTag}
          className="px-4 py-2.5 bg-slate-700 hover:bg-slate-600 text-slate-300 rounded-lg text-sm transition-colors"
        >
          Add
        </button>
      </div>
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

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

  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // ── Client-side validation ─────────────────────────────────────────────────

  function validate(): string | null {
    if (businessName.trim().length < 2) return "Business name must be at least 2 characters.";
    if (businessDescription.trim().length < 10) return "Business description must be at least 10 characters.";
    if (services.length === 0) return "Add at least one service or product.";
    if (targetClientTypes.length === 0) return "Add at least one ideal client type.";
    if (targetIndustries.length === 0) return "Add at least one target industry.";
    if (targetLocation.trim().length < 2) return "Target location is required.";
    return null;
  }

  // ── Submit ─────────────────────────────────────────────────────────────────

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

      // Store enrichment suggestions in sessionStorage so the preview page
      // can display them without needing them in the GET response.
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

      {/* Content */}
      <main className="max-w-3xl mx-auto px-4 py-12">
        {/* Title */}
        <div className="mb-10">
          <span className="inline-block bg-violet-600/20 text-violet-400 text-xs font-semibold px-3 py-1 rounded-full border border-violet-500/30 mb-4">
            Step 1 of 2
          </span>
          <h1 className="text-3xl font-bold text-white tracking-tight">
            Tell us about your business
          </h1>
          <p className="text-slate-400 mt-2">
            Our AI will use this to build a structured discovery profile and find the most relevant leads for you.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-8">
          {/* Error */}
          {error && (
            <div className="bg-red-500/10 border border-red-500/30 text-red-400 text-sm rounded-lg px-4 py-3">
              {error}
            </div>
          )}

          {/* Card: Basic Info */}
          <div className="bg-slate-900/60 backdrop-blur-xl border border-slate-800/60 rounded-2xl p-6 space-y-6">
            <h2 className="text-base font-semibold text-white">Basic Information</h2>

            <div className="space-y-2">
              <label htmlFor="business-name" className="block text-sm font-medium text-slate-300">
                Business Name <span className="text-violet-400">*</span>
              </label>
              <input
                id="business-name"
                type="text"
                required
                value={businessName}
                onChange={(e) => setBusinessName(e.target.value)}
                placeholder="e.g. Meridian Accounting Services"
                className="w-full bg-slate-800/60 border border-slate-700/60 text-white placeholder-slate-500 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-violet-500/60 transition-all"
              />
            </div>

            <div className="space-y-2">
              <label htmlFor="business-description" className="block text-sm font-medium text-slate-300">
                Business Description <span className="text-violet-400">*</span>
              </label>
              <textarea
                id="business-description"
                required
                value={businessDescription}
                onChange={(e) => setBusinessDescription(e.target.value)}
                placeholder="Describe what your business does and who you help. The more detail, the better the AI profile."
                rows={4}
                className="w-full bg-slate-800/60 border border-slate-700/60 text-white placeholder-slate-500 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-violet-500/60 transition-all resize-none"
              />
              <p className="text-xs text-slate-500">{businessDescription.length} chars (min 10)</p>
            </div>
          </div>

          {/* Card: Services & Clients */}
          <div className="bg-slate-900/60 backdrop-blur-xl border border-slate-800/60 rounded-2xl p-6 space-y-6">
            <h2 className="text-base font-semibold text-white">Services & Target Clients</h2>

            <TagInput
              id="services"
              label="Services / Products"
              tags={services}
              onAdd={(v) => setServices([...services, v])}
              onRemove={(i) => setServices(services.filter((_, idx) => idx !== i))}
              placeholder="e.g. GST Filing, Payroll Management"
              required
            />

            <TagInput
              id="client-types"
              label="Ideal Client Types"
              tags={targetClientTypes}
              onAdd={(v) => setTargetClientTypes([...targetClientTypes, v])}
              onRemove={(i) => setTargetClientTypes(targetClientTypes.filter((_, idx) => idx !== i))}
              placeholder="e.g. SME, Restaurant Owner, Retailer"
              required
            />

            <TagInput
              id="industries"
              label="Target Industries"
              tags={targetIndustries}
              onAdd={(v) => setTargetIndustries([...targetIndustries, v])}
              onRemove={(i) => setTargetIndustries(targetIndustries.filter((_, idx) => idx !== i))}
              placeholder="e.g. Food & Beverage, Retail, Manufacturing"
              required
            />
          </div>

          {/* Card: Location & Settings */}
          <div className="bg-slate-900/60 backdrop-blur-xl border border-slate-800/60 rounded-2xl p-6 space-y-6">
            <h2 className="text-base font-semibold text-white">Location & Discovery Settings</h2>

            <div className="space-y-2">
              <label htmlFor="location" className="block text-sm font-medium text-slate-300">
                Target Location <span className="text-violet-400">*</span>
              </label>
              <input
                id="location"
                type="text"
                required
                value={targetLocation}
                onChange={(e) => setTargetLocation(e.target.value)}
                placeholder="e.g. Coimbatore, Tamil Nadu"
                className="w-full bg-slate-800/60 border border-slate-700/60 text-white placeholder-slate-500 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-violet-500/60 transition-all"
              />
            </div>

            <TagInput
              id="excluded-keywords"
              label="Excluded Keywords (optional)"
              tags={excludedKeywords}
              onAdd={(v) => setExcludedKeywords([...excludedKeywords, v])}
              onRemove={(i) => setExcludedKeywords(excludedKeywords.filter((_, idx) => idx !== i))}
              placeholder="e.g. jobs, training, franchise"
            />

            <div className="space-y-2">
              <label htmlFor="lead-count" className="block text-sm font-medium text-slate-300">
                Desired Lead Count
              </label>
              <select
                id="lead-count"
                value={desiredLeadCount}
                onChange={(e) => setDesiredLeadCount(Number(e.target.value))}
                className="w-full bg-slate-800/60 border border-slate-700/60 text-white rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-violet-500/60 transition-all"
              >
                {[25, 50, 100, 150, 200].map((n) => (
                  <option key={n} value={n}>{n} leads</option>
                ))}
              </select>
            </div>
          </div>

          {/* Submit */}
          <button
            id="generate-profile-button"
            type="submit"
            disabled={loading}
            className="w-full bg-violet-600 hover:bg-violet-500 disabled:opacity-60 disabled:cursor-not-allowed text-white font-semibold rounded-xl py-3.5 text-base transition-all duration-200 flex items-center justify-center gap-3 shadow-lg shadow-violet-500/20"
          >
            {loading ? (
              <>
                <svg className="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                AI is building your profile&hellip;
              </>
            ) : (
              <>
                <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
                </svg>
                Generate AI Profile
              </>
            )}
          </button>
        </form>
      </main>
    </div>
  );
}
