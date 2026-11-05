import { useHouseWritable } from '../../data/readiness';
import { useEffect, useMemo, useRef, useState } from 'react';
import { CATALOG_BY_KEY } from '../../game/catalog';
import { isLoved, speciesOf } from '../../game/pets';
import { useItems } from '../../data/items';
import { feedPet, renamePet, usePets, type Pet } from '../../data/pets';
import { useNow } from '../../lib/useNow';
import { useOnline } from '../../lib/online';
import { beginInteraction } from '../../lib/interaction';
import { BottomSheet } from '../../ui/BottomSheet';
import { SpriteIcon } from '../../ui/SpriteIcon';
import { toast } from '../decorate/editStore';
import { FullnessBar, PetIcon, RarityBadge } from './PetBits';
import { openPet, usePetUi } from './petUi';

/** Details for one pet: rename, hunger, and feeding from your stored food. */
export function PetSheet() {
  const id = usePetUi((s) => s.openPetId);
  const pet = usePets((s) => s.pets.find((p) => p.id === id));
  // A different selection or closing the sheet owns a different feedback lifetime.
  return pet ? <PetDetails key={pet.id} pet={pet} /> : null;
}

function PetDetails({ pet }: { pet: Pet }) {
  const items = useItems((s) => s.items);
  const now = useNow(5000);
  const [name, setName] = useState<{ id: string; value: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const online = useHouseWritable();
  const [feedback, setFeedback] = useState<{ food: string; sequence: number } | null>(null);
  const active = useRef(true);
  const pending = useRef(false);
  const sequence = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      clearTimeout(timer.current);
    };
  }, []);

  const food = useMemo(() => {
    const byKey = new Map<string, string[]>();
    for (const i of items) {
      if (i.is_placed || CATALOG_BY_KEY[i.item_key]?.kind !== 'food') continue;
      byKey.set(i.item_key, [...(byKey.get(i.item_key) ?? []), i.id]);
    }
    return [...byKey.entries()];
  }, [items]);

  const sp = speciesOf(pet.species_key);
  const value = name?.id === pet.id ? name.value : pet.name;

  async function feed(itemId: string) {
    if (pending.current || !online) return;
    pending.current = true;
    clearTimeout(timer.current);
    setFeedback(null);
    setBusy(true);
    const foodKey = items.find((item) => item.id === itemId)?.item_key;
    const sound = beginInteraction();
    let err: string | null;
    try {
      err = await feedPet(pet.id, itemId);
    } catch {
      err = 'Could not feed your pet. Please try again.';
    }
    pending.current = false;
    if (!active.current) return;
    setBusy(false);
    sound(err ? 'action.reject' : 'pet.feed');
    toast(err ?? `${pet.name} enjoyed that.`);
    if (!err && foodKey) {
      setFeedback({ food: foodKey, sequence: ++sequence.current });
      timer.current = setTimeout(() => setFeedback(null), 1200);
    }
  }

  return (
    <BottomSheet open title="Your pet" onClose={() => openPet(null)}>
      <div className="flex items-center gap-3">
        <div
          key={feedback?.sequence ?? 0}
          className={`pet-feed-portrait${feedback ? ' pet-fed' : ''}`}
        >
          <PetIcon species={pet.species_key} box={64} />
          {feedback && (
            <span className="pet-food-pop" aria-hidden>
              <SpriteIcon itemKey={feedback.food} box={24} />
            </span>
          )}
        </div>
        <div className="min-w-0 flex-1">
          <label className="block text-xs">
            Name
            <input
              value={value}
              disabled={!online}
              maxLength={30}
              onChange={(e) => setName({ id: pet.id, value: e.target.value })}
              onBlur={() => {
                if (useOnline.getState().online && name?.id === pet.id && name.value.trim()) {
                  void renamePet(pet.id, name.value);
                }
                setName(null);
              }}
              className="w-full border-2 border-ink bg-white p-2 text-ink"
            />
          </label>
          <p className="mt-1 flex items-center gap-2 text-sm">
            {sp?.name} {sp && <RarityBadge rarity={sp.rarity} />}
          </p>
          {isLoved(pet.last_petted_at, now) && <p className="mt-1 text-xs">💗 Feeling loved</p>}
        </div>
      </div>
      <div className="mt-3">
        <FullnessBar fullness={pet.fullness} lastFedAt={pet.last_fed_at} now={now} />
      </div>
      <h3 className="mt-4 font-pixel text-lg">Feed</h3>
      {food.length === 0 ? (
        <p className="text-sm">No food in your fridge. Buy some in the Shop.</p>
      ) : (
        <ul className="mt-1 grid grid-cols-3 gap-2">
          {food.map(([key, ids]) => (
            <li key={key}>
              <button
                disabled={busy || !online}
                onClick={() => void feed(ids[0])}
                className="flex w-full flex-col items-center gap-1 border-2 border-ink bg-white p-2 text-xs"
              >
                <SpriteIcon itemKey={key} box={32} />
                <span className="font-pixel">{CATALOG_BY_KEY[key].name}</span>
                <span>x{ids.length}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </BottomSheet>
  );
}
