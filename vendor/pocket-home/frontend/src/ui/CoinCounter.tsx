import { useEffect, useRef, useState } from 'react';
import { playSound } from '../lib/sound';

/** Coins + streak for the header. When coins go up, a "+N" floats up beside it. */
export function CoinCounter({ coins, streak }: { coins: number; streak: number }) {
  const prev = useRef(coins);
  const [gain, setGain] = useState<{ n: number; id: number } | null>(null);
  useEffect(() => {
    if (coins > prev.current) {
      const n = coins - prev.current;
      setGain({ n, id: Date.now() });
      playSound('coin');
      const t = setTimeout(() => setGain(null), 1600);
      prev.current = coins;
      return () => clearTimeout(t);
    }
    prev.current = coins;
  }, [coins]);
  return (
    <span className="relative">
      🪙 {coins} · 🔥 {streak}
      {gain && (
        <span
          key={gain.id}
          className="coin-gain pointer-events-none absolute -top-1 right-0 font-pixel text-butter"
          aria-live="polite"
        >
          +{gain.n}
        </span>
      )}
    </span>
  );
}
