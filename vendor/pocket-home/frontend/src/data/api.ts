import { env } from '../lib/env';
import { supabase } from './supabase';

const TIMEOUT_MS = 8000;

async function once(path: string, init: RequestInit): Promise<Response> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS);
  try {
    return await fetch(`${env.apiBaseUrl}${path}`, { ...init, signal: ctrl.signal });
  } finally {
    clearTimeout(timer);
  }
}

/** FastAPI call: 8s timeout, one retry. Callers must never block core screens on this. */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const { data } = await supabase.auth.getSession();
  const headers = new Headers(init.headers);
  if (data.session) headers.set('Authorization', `Bearer ${data.session.access_token}`);
  const opts = { ...init, headers };
  try {
    return await once(path, opts);
  } catch {
    return await once(path, opts);
  }
}
