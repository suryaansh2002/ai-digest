import { useMemo, useState } from 'react';
import { CATALOG_BY_KEY } from '../../game/catalog';
import { sellItem, sellValue, useItems, type Item } from '../../data/items';
import { useHouseWritable } from '../../data/readiness';
import { useSession } from '../../data/session';
import { OFFLINE_HINT } from '../../lib/online';
import { useNow } from '../../lib/useNow';
import { beginInteraction } from '../../lib/interaction';
import { BottomSheet } from '../../ui/BottomSheet';
import { SpriteIcon } from '../../ui/SpriteIcon';
import { startPlacing, toast, useEdit } from './editStore';
import { useFavourites } from '../../data/favourites';
import { filterPieces, NO_FILTER, type CatalogFilter } from '../../game/catalogFilter';
import { collectionOf } from '../../game/collections';
import { CatalogFilters, FavouriteStar } from '../shop/CatalogFilters';

type Group = { key: string; ids: string[]; sale: { item: Item; value: number } | null };

/** The copy worth the most coins right now, so keeping an older one costs you the least. */
function bestSale(items: Item[], now: number) {
  let best: Group['sale'] = null;
  for (const item of items) {
    const value = sellValue(item, now);
    if (value !== null && (!best || value > best.value)) best = { item, value };
  }
  return best;
}

/** Stored (unplaced) furniture and decor, grouped by type. Tap one to place it, or sell it back. */
export function InventorySheet() {
  const open = useEdit((s) => s.inventoryOpen);
  const items = useItems((s) => s.items);
  const room = useSession((s) => s.room);
  const writable = useHouseWritable();
  const now = useNow(60_000);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState<CatalogFilter>(NO_FILTER);
  const { favourites, toggle: toggleStar } = useFavourites();
  const groups = useMemo(() => {
    const byKey = new Map<string, Item[]>();
    for (const i of items) {
      if (i.is_placed || !CATALOG_BY_KEY[i.item_key]?.placement) continue;
      byKey.set(i.item_key, [...(byKey.get(i.item_key) ?? []), i]);
    }
    return [...byKey.entries()].map(([key, copies]): Group => ({
      key,
      ids: copies.map((c) => c.id),
      sale: bestSale(copies, now),
    }));
  }, [items, now]);
  const selling = groups.find((g) => g.key === confirming && g.sale) ?? null;
  const shown = useMemo(
    () =>
      filterPieces(
        groups.map((g) => ({ ...g, name: CATALOG_BY_KEY[g.key].name })),
        filter,
        favourites,
      ),
    [groups, filter, favourites],
  );

  async function sell(group: Group) {
    if (!room || !group.sale || busy) return;
    const sound = beginInteraction();
    setBusy(true);
    const result = await sellItem(room.id, group.sale.item.id);
    setBusy(false);
    setConfirming(null);
    sound(result.error ? 'action.reject' : 'shop.buy');
    toast(
      result.error ??
        `Sold ${CATALOG_BY_KEY[group.key].name} for ${result.refund} ${result.refund === 1 ? 'coin' : 'coins'}.`,
    );
  }

  return (
    <BottomSheet
      open={open}
      title="Inventory"
      onClose={() => {
        setConfirming(null);
        useEdit.setState({ inventoryOpen: false });
      }}
    >
      {selling?.sale && (
        <div
          role="alertdialog"
          aria-label="Sell this piece"
          className="pixel-panel mb-3 space-y-2 p-3 text-sm"
        >
          <p>
            Sell <strong>{CATALOG_BY_KEY[selling.key].name}</strong> back to the store for{' '}
            <strong>
              {selling.sale.value} {selling.sale.value === 1 ? 'coin' : 'coins'}
            </strong>
            ?{' '}
            {selling.ids.length > 1
              ? 'You have more than one; this sells the one worth the most. '
              : ''}
            The coins go to your shared wallet.
          </p>
          <div className="flex gap-2">
            <button
              className="pixel-btn flex-1"
              onClick={() => void sell(selling)}
              disabled={busy || !writable}
              title={!writable ? OFFLINE_HINT : undefined}
            >
              {busy ? 'Selling…' : 'Sell'}
            </button>
            <button
              className="pixel-btn flex-1"
              onClick={() => setConfirming(null)}
              disabled={busy}
            >
              Keep it
            </button>
          </div>
        </div>
      )}
      {groups.length === 0 ? (
        <p className="text-sm">
          Nothing in storage. Buy something in the Shop, or store a placed item.
        </p>
      ) : (
        <>
          <div className="-mx-4">
            <CatalogFilters
              label="stored pieces"
              filter={filter}
              onChange={setFilter}
              rooms={[
                ...new Set(groups.map((g) => collectionOf(g.key)).filter((c) => c !== undefined)),
              ]}
              favouriteCount={groups.filter((g) => favourites.has(g.key)).length}
              shown={shown.length}
              total={groups.length}
            />
          </div>
          <ul className="grid grid-cols-3 gap-2">
            {shown.map(({ key, ids, sale }) => (
              <li key={key} className="relative flex flex-col gap-1">
                <FavouriteStar
                  name={CATALOG_BY_KEY[key].name}
                  on={favourites.has(key)}
                  onToggle={() => toggleStar(key)}
                />
                <button
                  className="flex w-full flex-col items-center gap-1 border-2 border-ink bg-white p-2 text-xs"
                  onClick={() => startPlacing(ids[0])}
                >
                  <SpriteIcon itemKey={key} />
                  <span className="font-pixel">{CATALOG_BY_KEY[key].name}</span>
                  <span>x{ids.length}</span>
                </button>
                {sale && (
                  <button
                    className="pixel-btn text-xs"
                    aria-label={`Sell ${CATALOG_BY_KEY[key].name} for ${sale.value} coins`}
                    onClick={() => setConfirming(key)}
                    disabled={!writable || busy}
                    title={!writable ? OFFLINE_HINT : undefined}
                  >
                    Sell {sale.value}
                  </button>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </BottomSheet>
  );
}
