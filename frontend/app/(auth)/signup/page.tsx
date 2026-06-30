"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { supabase } from "@/lib/supabase";

function AuthBrand() {
  return (
    <Link href="/" className="inline-flex items-center gap-3">
      <span className="brand-mark">bd</span>
      <span className="text-sm font-black uppercase tracking-[0.18em] text-[#253237]/70">Discovery Engine</span>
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

export default function SignupPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);
    try {
      const { error } = await supabase.auth.signUp({ email, password });
      if (error) throw error;
      router.replace("/profile/new");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Sign up failed. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app-canvas flex min-h-screen items-center justify-center px-4 py-10">
      <div className="grid w-full max-w-5xl overflow-hidden rounded-[2rem] border border-[#769FCD]/35 bg-[#F7FBFC]/80 shadow-[0_30px_90px_rgba(37,50,55,0.13)] md:grid-cols-[1.05fr_0.95fr]">
        <main className="p-6 sm:p-10">
          <AuthBrand />
          <div className="mt-12 max-w-md">
            <p className="kicker">New account</p>
            <h2 className="mt-5 text-4xl font-black tracking-[-0.06em] text-[#253237]">Create your workspace</h2>
            <p className="mt-2 text-sm leading-6 text-[#253237]/70">Set up access, then move straight into the business profile that powers discovery.</p>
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
                autoComplete="new-password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 8 characters"
                className="ui-input"
              />
            </div>

            <div>
              <label htmlFor="confirm-password" className="field-label">Confirm password</label>
              <input
                id="confirm-password"
                type="password"
                autoComplete="new-password"
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter your password"
                className="ui-input"
              />
            </div>

            <button id="create-account-button" type="submit" disabled={loading} className="btn-primary w-full px-5 py-3.5 text-sm">
              {loading ? <><LoadingDots /> Creating account</> : "Create account"}
            </button>
          </form>

          <p className="mt-7 max-w-md text-center text-sm font-semibold text-[#253237]/60">
            Already have an account?{" "}
            <Link href="/login" className="font-black text-[#253237] underline decoration-[#769FCD] underline-offset-4">
              Sign in
            </Link>
          </p>
        </main>

        <aside className="hidden bg-[#253237] p-10 text-[#F7FBFC] md:flex md:flex-col md:justify-between">
          <div>
            <span className="inline-flex rounded-full border border-[#F7FBFC]/22 px-3 py-1 text-xs font-black uppercase tracking-[0.18em] text-[#F7FBFC]/70">
              Clean lead engine
            </span>
            <h1 className="mt-8 text-5xl font-black leading-[0.95] tracking-[-0.07em]">
              A product face for your discovery backend.
            </h1>
            <p className="mt-5 text-sm leading-7 text-[#F7FBFC]/70">
              The UI is restrained and practical, with strong typography and a simple palette instead of generic AI gradients.
            </p>
          </div>
          <div className="rounded-3xl border border-[#F7FBFC]/18 bg-[#F7FBFC]/8 p-5">
            <p className="text-xs font-black uppercase tracking-[0.2em] text-[#F7FBFC]/58">Next step</p>
            <p className="mt-2 text-xl font-black tracking-[-0.04em]">Create profile → review → discover</p>
          </div>
        </aside>
      </div>
    </div>
  );
}
