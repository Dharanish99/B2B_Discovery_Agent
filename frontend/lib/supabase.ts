/**
 * Supabase client singleton for frontend use.
 *
 * Exports a pre-initialized Supabase client configured with the public
 * (anon) key. Safe for use in browser components and subject to Row Level
 * Security (RLS) policies.
 *
 * Usage:
 *   import { supabase } from "@/lib/supabase";
 *   const { data, error } = await supabase.from("business_profiles").select("*");
 *
 * For per-request client instances (Server Components, Route Handlers),
 * use @/lib/supabase/client instead.
 */

import { createClient } from "@supabase/supabase-js";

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

/**
 * Pre-initialized Supabase client using the anon key.
 *
 * This client is subject to Row Level Security — users can only access
 * their own data. The backend service role key bypasses RLS for worker
 * operations.
 */
export const supabase = createClient(supabaseUrl, supabaseAnonKey);
