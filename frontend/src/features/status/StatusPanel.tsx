import { useEffect, useState } from 'react';
import { apiFetch } from '../../data/api';
import { checkSupabase } from '../../data/supabase';

type Check = { ok: boolean | null; message: string };
const pending: Check = { ok: null, message: 'Checking...' };

function Row({ label, check }: { label: string; check: Check }) {
  const dot = check.ok === null ? 'bg-butter' : check.ok ? 'bg-mint' : 'bg-blush';
  return (
    <li className="flex items-start gap-2 py-1">
      <span className={`mt-1.5 h-3 w-3 shrink-0 ${dot}`} aria-hidden />
      <span>
        <strong className="font-pixel">{label}:</strong> {check.message}
      </span>
    </li>
  );
}

async function fetchMe(): Promise<Check> {
  try {
    const r = await apiFetch('/v1/me');
    const j = await r.json();
    return r.ok
      ? { ok: true, message: `user_id ${j.user_id}` }
      : { ok: false, message: j.detail ?? `Error ${r.status}` };
  } catch {
    return { ok: false, message: 'Server not reachable' };
  }
}

/** Diagnostics: proves Supabase, FastAPI and the auth chain all connect. */
export function StatusPanel() {
  const [sb, setSb] = useState<Check>(pending);
  const [api, setApi] = useState<Check>(pending);
  const [me, setMe] = useState<Check>(pending);

  useEffect(() => {
    checkSupabase().then((r) => setSb(r));
    apiFetch('/health')
      .then((r) => r.json())
      .then((j) => setApi({ ok: true, message: `Server ${j.status} (v${j.version})` }))
      .catch(() => setApi({ ok: false, message: 'Server not reachable (core app still works)' }));
  }, []);

  // Runs by itself when the panel mounts (the state already starts as "Checking...").
  useEffect(() => {
    void fetchMe().then(setMe);
  }, []);

  function callMe() {
    setMe({ ok: null, message: 'Waking the server...' });
    void fetchMe().then(setMe);
  }

  return (
    <section className="pixel-panel p-4 text-sm">
      <h2 className="font-pixel text-xl">Setup check</h2>
      <ul>
        <Row label="Supabase" check={sb} />
        <Row label="Server" check={api} />
        <Row label="Auth chain" check={me} />
      </ul>
      <button className="pixel-btn mt-2" onClick={callMe}>
        Test again
      </button>
    </section>
  );
}
