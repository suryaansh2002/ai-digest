import { useHouseWritable } from '../../data/readiness';
import { useMemo, useState } from 'react';
import { CATALOG_BY_KEY, entriesOfKind, type Kind } from '../../game/catalog';
import { buyItem, setRoomTheme, useItems } from '../../data/items';
import { useSession } from '../../data/session';
import { buyEgg } from '../../data/pets';
import { OFFLINE_HINT } from '../../lib/online';
import { useAreas } from '../../data/areas';
import { beginInteraction } from '../../lib/interaction';
import { toast } from '../decorate/editStore';
import { SpriteIcon } from '../../ui/SpriteIcon';

const TABS: { kind: Kind; label: string }[] = [
  { kind: 'furniture', label: 'Furniture' },
  { kind: 'decor', label: 'Decor' },
  { kind: 'wall', label: 'Walls' },
  { kind: 'floor', label: 'Floors' },
  { kind: 'food', label: 'Food' },
  { kind: 'egg', label: 'Eggs' },
];

export function ShopPanel() {
  const [kind, setKind] = useState<Kind>('furniture');
  const [busy, setBusy] = useState<string | null>(null);
  const online = useHouseWritable();
  const room = useSession((s) => s.room);
  const items = useItems((s) => s.items);
  const a = useAreas();
  const living = a.activeAreaId === a.livingAreaId;

  const owned = useMemo(() => {
    const m = new Map<string, number>();
    for (const i of items) m.set(i.item_key, (m.get(i.item_key) ?? 0) + 1);
    return m;
  }, [items]);

  if (!room) return null;
  const entries = entriesOfKind(kind).filter((e) => e.purchasable);

  async function buy(key: string) {
    const sound = beginInteraction();
    setBusy(key);
    const isEgg = CATALOG_BY_KEY[key].kind === 'egg';
    const err = isEgg ? await buyEgg(room!.id) : await buyItem(room!.id, key);
    setBusy(null);
    sound(err ? 'action.reject' : 'shop.buy');
    toast(
      err ??
        (isEgg
          ? 'Egg bought. It hatches in 30 minutes. Check the Pets tab.'
          : `Bought ${CATALOG_BY_KEY[key].name}. Find it in your inventory.`),
    );
  }
  async function use(key: string, which: 'wall_key' | 'floor_key') {
    const sound = beginInteraction();
    const ok = await setRoomTheme(room!.id, { [which]: key });
    sound(ok ? 'room.theme' : 'action.reject');
    if (!ok) toast("Couldn't change that. Try again.");
  }

  return (
    <div className="relative flex h-full flex-col">
      <div className="flex items-center justify-between px-4 py-2">
        <h1 className="font-pixel text-2xl">Shop</h1>
        <span className="font-pixel text-butter">🪙 {room.coins}</span>
      </div>
      <div className="flex gap-2 overflow-x-auto px-4 pb-2" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.kind}
            role="tab"
            aria-selected={kind === t.kind}
            onClick={() => setKind(t.kind)}
            className={`shrink-0 border-2 border-ink px-3 font-pixel text-sm ${kind === t.kind ? 'bg-butter text-ink' : 'bg-mist text-ink'}`}
          >
            {t.label}
          </button>
        ))}
      </div>
      {!living && (kind === 'wall' || kind === 'floor') && (
        <p className="px-4 pb-2 text-sm">Themes currently apply to the living room.</p>
      )}
      <ul className="grid min-h-0 flex-1 grid-cols-2 gap-3 overflow-y-auto px-4 pb-4 sm:grid-cols-3">
        {entries.map((e) => {
          const inUse =
            (kind === 'wall' && room.wall_key === e.key) ||
            (kind === 'floor' && room.floor_key === e.key);
          const tooPoor = room.coins < e.price;
          const count = owned.get(e.key);
          return (
            <li
              key={e.key}
              className="pixel-panel flex flex-col items-center gap-1 p-3 text-center text-sm"
            >
              <SpriteIcon itemKey={e.key} box={56} />
              <span className="font-pixel">{e.name}</span>
              {kind === 'wall' || kind === 'floor' ? (
                <button
                  className="pixel-btn w-full"
                  disabled={inUse || !online || !living}
                  title={online ? undefined : OFFLINE_HINT}
                  onClick={() => void use(e.key, kind === 'wall' ? 'wall_key' : 'floor_key')}
                >
                  {inUse ? 'In use' : 'Use'}
                </button>
              ) : (
                <>
                  <span className="text-butter" style={{ color: 'var(--ink)' }}>
                    🪙 {e.price}
                    {count ? ` · own ${count}` : ''}
                  </span>
                  <button
                    className="pixel-btn w-full"
                    disabled={!online || tooPoor || busy === e.key}
                    title={online ? undefined : OFFLINE_HINT}
                    onClick={() => void buy(e.key)}
                  >
                    {!online ? 'Offline' : tooPoor ? 'Not enough coins' : 'Buy'}
                  </button>
                </>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
