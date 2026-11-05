import { useHouseWritable } from '../../data/readiness';
import { useMemo, useRef, useState } from 'react';
import { CATALOG_BY_KEY } from '../../game/catalog';
import { speciesOf } from '../../game/pets';
import { useItems } from '../../data/items';
import { hatchEgg, usePets } from '../../data/pets';
import { useNow } from '../../lib/useNow';
import { useOnline } from '../../lib/online';
import { beginInteraction } from '../../lib/interaction';
import { toast } from '../decorate/editStore';
import { FullnessBar, PetIcon, RarityBadge } from './PetBits';
import { openPet, usePetUi } from './petUi';

function countdown(ms: number) {
  const s = Math.max(0, Math.ceil(ms / 1000));
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, '0')}`;
}

export function PetsPage() {
  const { pets, eggs, loaded } = usePets();
  const items = useItems((s) => s.items);
  const now = useNow(1000);
  const online = useHouseWritable();
  const pendingHatches = useRef(new Set<string>());
  const [hatching, setHatching] = useState<ReadonlySet<string>>(() => new Set());
  const waiting = eggs.filter((e) => !e.hatched);
  const fridge = useMemo(() => {
    const m = new Map<string, number>();
    for (const i of items)
      if (!i.is_placed && CATALOG_BY_KEY[i.item_key]?.kind === 'food')
        m.set(i.item_key, (m.get(i.item_key) ?? 0) + 1);
    return [...m.entries()];
  }, [items]);

  async function hatch(id: string) {
    if (!useOnline.getState().online || pendingHatches.current.has(id)) return;
    pendingHatches.current.add(id);
    setHatching(new Set(pendingHatches.current));
    const sound = beginInteraction();
    try {
      const r = await hatchEgg(id);
      if ('error' in r) {
        sound('action.reject');
        toast(r.error);
      } else {
        sound('pet.hatch');
        usePetUi.setState({ hatched: r.pet.id });
      }
    } finally {
      pendingHatches.current.delete(id);
      setHatching(new Set(pendingHatches.current));
    }
  }

  return (
    <div className="h-full overflow-y-auto px-4 pb-6">
      <h1 className="py-2 font-pixel text-2xl">Pets</h1>

      <h2 className="mb-2 font-pixel text-lg text-butter">Nursery</h2>
      {waiting.length === 0 ? (
        <p className="pixel-panel mb-4 p-3 text-sm">No eggs. Buy one in the Shop.</p>
      ) : (
        <ul className="mb-4 grid gap-3 sm:grid-cols-2">
          {waiting.map((e) => {
            const left = new Date(e.hatches_at).getTime() - now;
            const ready = left <= 0;
            return (
              <li key={e.id} className="pixel-panel flex items-center gap-3 p-3">
                <span className="text-4xl" aria-hidden>
                  🥚
                </span>
                <div className="flex-1 text-sm">
                  <p className="font-pixel">Forest egg</p>
                  <p>{ready ? 'Ready to hatch!' : `Hatches in ${countdown(left)}`}</p>
                </div>
                <button
                  className="pixel-btn"
                  disabled={!ready || !online || hatching.has(e.id)}
                  aria-busy={hatching.has(e.id)}
                  title={online ? undefined : "You're offline"}
                  onClick={() => void hatch(e.id)}
                >
                  Hatch
                </button>
              </li>
            );
          })}
        </ul>
      )}

      <h2 className="mb-2 font-pixel text-lg text-butter">Your pets</h2>
      {!loaded ? (
        <p className="font-pixel">Loading...</p>
      ) : pets.length === 0 ? (
        <p className="pixel-panel mb-4 p-3 text-sm">No pets yet. Hatch an egg to meet one.</p>
      ) : (
        <ul className="mb-4 grid gap-3 sm:grid-cols-2">
          {pets.map((p) => {
            const sp = speciesOf(p.species_key);
            return (
              <li key={p.id}>
                <button
                  className="pixel-panel flex w-full items-center gap-3 p-3 text-left"
                  onClick={() => openPet(p.id)}
                  aria-label={`${p.name}, open details`}
                >
                  <PetIcon species={p.species_key} />
                  <span className="min-w-0 flex-1 text-sm">
                    <span className="flex items-center gap-2">
                      <strong className="truncate font-pixel">{p.name}</strong>
                      {sp && <RarityBadge rarity={sp.rarity} />}
                    </span>
                    <span className="block text-xs opacity-70">{sp?.name}</span>
                    <FullnessBar fullness={p.fullness} lastFedAt={p.last_fed_at} now={now} />
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}

      <h2 className="mb-2 font-pixel text-lg text-butter">Fridge</h2>
      <p className="pixel-panel p-3 text-sm">
        {fridge.length === 0
          ? 'Empty. Buy food in the Shop.'
          : fridge.map(([k, n]) => `${CATALOG_BY_KEY[k].name} x${n}`).join(' · ')}
      </p>
    </div>
  );
}
