import { useEffect, useState } from 'react';

/**
 * True only once `active` has stayed true for `delayMs` without a break; false again the moment it
 * stops. Use it so a brief blip (a drop that recovers in under a second) never flashes a banner.
 */
export function useAfterDelay(active: boolean, delayMs: number): boolean {
  const [elapsed, setElapsed] = useState(false);
  useEffect(() => {
    if (!active) return;
    const timer = setTimeout(() => setElapsed(true), delayMs);
    return () => {
      clearTimeout(timer);
      setElapsed(false);
    };
  }, [active, delayMs]);
  return active && elapsed;
}
