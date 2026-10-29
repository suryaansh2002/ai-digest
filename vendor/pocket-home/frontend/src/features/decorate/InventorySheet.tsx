import { useMemo } from 'react';
import { CATALOG_BY_KEY } from '../../game/catalog';
import { useItems } from '../../data/items';
import { BottomSheet } from '../../ui/BottomSheet';
import { SpriteIcon } from '../../ui/SpriteIcon';
import { startPlacing, useEdit } from './editStore';

/** Stored (unplaced) furniture and decor, grouped by type. Tap one to place it. */
export function InventorySheet() {
  const open = useEdit((s) => s.inventoryOpen);
  const items = useItems((s) => s.items);
  const groups = useMemo(() => {
    const byKey = new Map<string, string[]>();
    for (const i of items) {
      if (i.is_placed || !CATALOG_BY_KEY[i.item_key]?.placement) continue;
      byKey.set(i.item_key, [...(byKey.get(i.item_key) ?? []), i.id]);
    }
    return [...byKey.entries()];
  }, [items]);

  return (
    <BottomSheet open={open} title="Inventory" onClose={() => useEdit.setState({ inventoryOpen: false })}>
      {groups.length === 0 ? (
        <p className="text-sm">Nothing in storage. Buy something in the Shop, or store a placed item.</p>
      ) : (
        <ul className="grid grid-cols-3 gap-2">
          {groups.map(([key, ids]) => (
            <li key={key}>
              <button className="flex w-full flex-col items-center gap-1 border-2 border-ink bg-white p-2 text-xs" onClick={() => startPlacing(ids[0])}>
                <SpriteIcon itemKey={key} />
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
