"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { supabase } from "@/lib/supabase";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

function AuthBrand() {
  return (
    <Link href="/" className="inline-flex items-center gap-3">
      <span className="brand-mark">bd</span>
      <span className="text-sm font-black uppercase tracking-[0.18em] text-[#253237]/68">Discovery Engine</span>
    </Link>
  );
}

function LoadingDots() {
  return (
    <span className="inline-flex gap-1" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <span key={i} className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#F7FBFC]" style={{ animationDelay: `${i * 120}ms` }} />
      ))}
    </span>
  );
}

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const { error: signInError } = await supabase.auth.signInWithPassword({ email, password });
      if (signInError) throw signInError;

      try {
        const { data: session } = await supabase.auth.getSession();
        const token = session?.session?.access_token;
        if (token) {
          const res = await fetch(`${API_URL}/api/v1/business-profiles/`, {
            headers: { Authorization: `Bearer ${token}` },
          });
          if (res.ok) {
            const profiles = await res.json();
            if (Array.isArray(profiles) && profiles.length > 0) {
              const sorted = [...profiles].sort(
                (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
              );
              router.replace(`/profile/${sorted[0].id}/preview`);
              return;
            }
          }
        }
      } catch {
        // If profile fetch fails for any reason, fall through to /profile/new
      }

      router.replace("/profile/new");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Sign in failed. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app-canvas flex min-h-screen items-center justify-center px-4 py-10">
      <div className="grid w-full max-w-5xl overflow-hidden rounded-[2rem] border border-[#769FCD]/35 bg-[#F7FBFC]/80 shadow-[0_30px_90px_rgba(37,50,55,0.13)] md:grid-cols-[0.95fr_1.05fr]">
        <aside className="hidden bg-[#253237] p-10 text-[#F7FBFC] md:flex md:flex-col md:justify-between">
          <div>
            <span className="inline-flex rounded-full border border-[#F7FBFC]/22 px-3 py-1 text-xs font-black uppercase tracking-[0.18em] text-[#F7FBFC]/70">
              Lead workspace
            </span>
            <h1 className="mt-8 text-5xl font-black leading-[0.95] tracking-[-0.07em]">
              Return to the leads that matter.
            </h1>
            <p className="mt-5 text-sm leading-7 text-[#F7FBFC]/70">
              The interface is intentionally quiet: create profiles, run discovery, review results, and move forward without visual noise.
            </p>
          </div>
          <div className="grid grid-cols-3 gap-3 text-center">
            {["Profile", "Search", "Review"].map((item) => (
              <div key={item} className="rounded-2xl border border-[#F7FBFC]/18 bg-[#F7FBFC]/8 p-3 text-xs font-black uppercase tracking-[0.14em] text-[#F7FBFC]/72">
                {item}
              </div>
            ))}
          </div>
        </aside>

        <main className="p-6 sm:p-10">
          <AuthBrand />
          <div className="mt-12 max-w-md">
            <p className="kicker">Sign in</p>
            <h2 className="mt-5 text-4xl font-black tracking-[-0.06em] text-[#253237]">Welcome back</h2>
            <p className="mt-2 text-sm leading-6 text-[#253237]/62">Use your account to open your latest profile or create a new discovery run.</p>
          </div>

          <form onSubmit={handleSubmit} className="mt-9 max-w-md space-y-5">
            {error && <div className="alert-box">{error}</div>}

            <div>
              <label htmlFor="email" className="field-label">Email address</label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="ui-input"
              />
            </div>

            <div>
              <label htmlFor="password" className="field-label">Password</label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="ui-input"
              />
            </div>

            <button id="sign-in-button" type="submit" disabled={loading} className="btn-primary w-full px-5 py-3.5 text-sm">
              {loading ? <><LoadingDots /> Signing in</> : "Sign in"}
            </button>
          </form>

          <p className="mt-7 max-w-md text-center text-sm font-semibold text-[#253237]/58">
            Don&apos;t have an account?{" "}
            <Link href="/signup" className="font-black text-[#253237] underline decoration-[#769FCD] underline-offset-4">
              Create one
            </Link>
          </p>
        </main>
      </div>
    </div>
  );
}
