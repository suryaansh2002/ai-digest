import { useEffect, useState } from 'react';
import { useLive } from '../../data/live';
import { env } from '../../lib/env';

/** Developer overlay: add ?debug=1 to the address. Shows FPS, connection state and a ping estimate. */
export function DebugOverlay({ getFps }: { getFps: () => number }) {
  const on = new URLSearchParams(location.search).get('debug') === '1';
  const connection = useLive((s) => s.connection);
  const [fps, setFps] = useState(0);
  const [ping, setPing] = useState<number | null>(null);

  useEffect(() => {
    if (!on) return;
    const f = setInterval(() => setFps(Math.round(getFps())), 500);
    const measure = async () => {
      const t = performance.now();
      try {
        await fetch(`${env.supabaseUrl}/auth/v1/health`, { headers: { apikey: env.supabaseAnonKey ?? '' }, cache: 'no-store' });
        setPing(Math.round(performance.now() - t));
      } catch {
        setPing(null);
      }
    };
    void measure();
    const p = setInterval(measure, 5000);
    return () => {
      clearInterval(f);
      clearInterval(p);
    };
  }, [on, getFps]);

  if (!on) return null;
  return (
    <p className="pointer-events-none absolute left-2 top-2 z-20 bg-dusk/80 px-2 py-1 font-mono text-xs" data-testid="debug">
      {fps} fps · {connection} · ping {ping ?? '?'} ms
    </p>
  );
}
