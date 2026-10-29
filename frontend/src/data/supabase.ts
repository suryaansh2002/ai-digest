import { createClient } from '@supabase/supabase-js';
import { env } from '../lib/env';

// Only the public anon key ever lives in the client. RLS protects the data.
export const supabaseConfigured = Boolean(env.supabaseUrl && env.supabaseAnonKey);

export const supabase = createClient(
  env.supabaseUrl ?? 'http://localhost:54321',
  env.supabaseAnonKey ?? 'missing-anon-key',
);

/** Phase 0 connection check: asks Supabase Auth for its health endpoint. */
export async function checkSupabase(): Promise<{ ok: boolean; message: string }> {
  if (!supabaseConfigured) {
    return { ok: false, message: 'Missing VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY in .env.local' };
  }
  try {
    const res = await fetch(`${env.supabaseUrl}/auth/v1/health`, {
      headers: { apikey: env.supabaseAnonKey! },
    });
    return res.ok
      ? { ok: true, message: 'Connected to Supabase' }
      : { ok: false, message: `Supabase answered ${res.status}` };
  } catch {
    return { ok: false, message: "Can't reach Supabase. Check your connection and the URL." };
  }
}
