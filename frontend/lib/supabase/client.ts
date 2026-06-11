/**
 * Supabase browser client initialization.
 *
 * Creates and exports a Supabase JS v2 client configured with the public
 * (anon) key. This client is safe to use in browser components and is
 * subject to Row Level Security (RLS) policies configured in your Supabase
 * project.
 *
 * For server-side operations requiring elevated privileges, use the backend
 * Python client initialized with the service role key instead.
 *
 * Usage:
 *   import { createClient } from "@/lib/supabase/client";
 *   const supabase = createClient();
 *   const { data, error } = await supabase.from("table").select("*");
 */

import { createBrowserClient } from "@supabase/ssr";

/**
 * Returns a Supabase browser client instance.
 *
 * This function reads credentials from Next.js public env vars, which are
 * embedded at build time and safe to expose to the browser. The anon key
 * has no elevated permissions — all access is gated by RLS policies.
 *
 * @returns Supabase client configured for browser use.
 * @throws Error if NEXT_PUBLIC_SUPABASE_URL or NEXT_PUBLIC_SUPABASE_ANON_KEY
 *         are not set in the environment.
 */
export function createClient() {
  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

  if (!supabaseUrl || !supabaseAnonKey) {
    throw new Error(
      "Missing Supabase environment variables.\n" +
        "Copy frontend/.env.local.example to frontend/.env.local and fill in:\n" +
        "  NEXT_PUBLIC_SUPABASE_URL\n" +
        "  NEXT_PUBLIC_SUPABASE_ANON_KEY"
    );
  }

  return createBrowserClient(supabaseUrl, supabaseAnonKey);
}
