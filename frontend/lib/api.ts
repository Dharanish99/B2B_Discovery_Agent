/**
 * API client with automatic Bearer token injection.
 *
 * All requests to the FastAPI backend go through apiGet / apiPost.
 * The Supabase session access_token is attached as an Authorization header
 * on every request.
 *
 * Usage:
 *   import { apiPost, apiGet } from "@/lib/api";
 *   const profile = await apiPost<BusinessProfileResponse>("/api/v1/business-profiles/", data);
 */

import { supabase } from "@/lib/supabase";

const BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// ── Auth header helper ────────────────────────────────────────────────────────

async function getAuthHeaders(): Promise<HeadersInit> {
  const {
    data: { session },
  } = await supabase.auth.getSession();

  const token = session?.access_token;
  if (!token) {
    throw new Error("Not authenticated. Please sign in.");
  }

  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${token}`,
  };
}

// ── HTTP helpers ──────────────────────────────────────────────────────────────

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const headers = await getAuthHeaders();
  const res = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({})) as { detail?: string };
    throw new Error(err.detail || `API error ${res.status}: ${res.statusText}`);
  }

  return res.json() as Promise<T>;
}

export async function apiGet<T>(path: string): Promise<T> {
  const headers = await getAuthHeaders();
  const res = await fetch(`${BASE_URL}${path}`, { headers });

  if (!res.ok) {
    const err = await res.json().catch(() => ({})) as { detail?: string };
    // 401 should redirect to login — throw a recognisable error
    if (res.status === 401) {
      throw new Error("UNAUTHORIZED");
    }
    throw new Error(err.detail || `API error ${res.status}: ${res.statusText}`);
  }

  return res.json() as Promise<T>;
}

export async function apiPatch<T>(path: string, body: unknown): Promise<T> {
  const headers = await getAuthHeaders();
  const res = await fetch(`${BASE_URL}${path}`, {
    method: "PATCH",
    headers,
    body: JSON.stringify(body),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({})) as { detail?: string };
    if (res.status === 401) {
      throw new Error("UNAUTHORIZED");
    }
    throw new Error(err.detail || `API error ${res.status}: ${res.statusText}`);
  }

  return res.json() as Promise<T>;
}
