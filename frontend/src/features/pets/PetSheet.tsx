import { useHouseWritable } from '../../data/readiness';
import { useMemo, useState } from 'react';
import { CATALOG_BY_KEY } from '../../game/catalog';
import { speciesOf } from '../../game/pets';
import { useItems } from '../../data/items';
import { feedPet, renamePet, usePets } from '../../data/pets';
import { useNow } from '../../lib/useNow';
import { useOnline } from '../../lib/online';
import { playSound } from '../../lib/sound';
import { BottomSheet } from '../../ui/BottomSheet';
import { SpriteIcon } from '../../ui/SpriteIcon';
import { toast } from '../decorate/editStore';
import { FullnessBar, PetIcon, RarityBadge } from './PetBits';
import { openPet, usePetUi } from './petUi';

/** Details for one pet: rename, hunger, and feeding from your stored food. */
export function PetSheet() {
  const id = usePetUi((s) => s.openPetId);
  const pet = usePets((s) => s.pets.find((p) => p.id === id));
  const items = useItems((s) => s.items);
  const now = useNow(5000);
  const [name, setName] = useState<{ id: string; value: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const online = useHouseWritable();

  const food = useMemo(() => {
    const byKey = new Map<string, string[]>();
    for (const i of items) {
      if (i.is_placed || CATALOG_BY_KEY[i.item_key]?.kind !== 'food') continue;
      byKey.set(i.item_key, [...(byKey.get(i.item_key) ?? []), i.id]);
    }
    return [...byKey.entries()];
  }, [items]);

  if (!pet) return null;
  const sp = speciesOf(pet.species_key);
  const value = name?.id === pet.id ? name.value : pet.name;

  async function feed(itemId: string) {
    if (!pet) return;
    setBusy(true);
    const err = await feedPet(pet.id, itemId);
    setBusy(false);
    playSound(err ? 'error' : 'pop');
    toast(err ?? `${pet.name} enjoyed that.`);
  }

  return (
    <BottomSheet open title="Your pet" onClose={() => openPet(null)}>
      <div className="flex items-center gap-3">
        <PetIcon species={pet.species_key} box={64} />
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
