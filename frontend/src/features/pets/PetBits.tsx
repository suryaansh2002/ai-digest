import {
  currentFullness,
  moodFor,
  MOOD_TEXT,
  petMeta,
  petSheetUrl,
  speciesOf,
  type Rarity,
} from '../../game/pets';

/** A pet's front-facing idle frame cut from its sheet (pixel-crisp), fitted into a square box. */
export function PetIcon({ species, box = 56 }: { species: string; box?: number }) {
  const m = petMeta[species];
  if (!m) return <span style={{ width: box, height: box }} />;
  const scale = Math.min(box / m.frameW, box / m.frameH);
  return (
    <span
      className="inline-flex items-center justify-center"
      style={{ width: box, height: box }}
      aria-hidden
    >
      <span
        style={{
          width: m.frameW,
          height: m.frameH,
          flex: 'none',
          backgroundImage: `url(${petSheetUrl(species)})`,
          backgroundPosition: '0 0',
          imageRendering: 'pixelated',
          transform: `scale(${scale})`,
        }}
      />
    </span>
  );
}

const RARITY_STYLE: Record<Rarity, string> = {
  common: 'bg-mint text-ink',
  uncommon: 'bg-sky text-ink',
  rare: 'bg-butter text-ink',
};
export function RarityBadge({ rarity }: { rarity: Rarity }) {
  return (
    <span className={`border-2 border-ink px-2 font-pixel text-xs ${RARITY_STYLE[rarity]}`}>
      {rarity}
    </span>
  );
}

export function FullnessBar({
  fullness,
  lastFedAt,
  now,
}: {
  fullness: number;
  lastFedAt: string;
  now: number;
}) {
  const f = currentFullness(fullness, lastFedAt, now);
  const mood = moodFor(f);
  const color = mood === 'happy' ? 'bg-mint' : mood === 'ok' ? 'bg-butter' : 'bg-blush';
  return (
    <div>
      <div
        className="h-3 w-full border-2 border-ink bg-white"
        role="progressbar"
        aria-valuenow={f}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Fullness"
      >
        <div className={`pet-fullness-fill h-full ${color}`} style={{ width: `${f}%` }} />
      </div>
      <p className="mt-1 text-xs">
        {MOOD_TEXT[mood]} · {f}% full
      </p>
    </div>
  );
}

export const speciesName = (key: string) => speciesOf(key)?.name ?? key;
