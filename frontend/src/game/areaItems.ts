import type { Item } from '../data/items';

/** One selection rule for rendering, geometry, picking and editing. */
export function areaItems(items: Item[], areaId: string | null, legacy = false): Item[] {
  return items.filter(
    (item) => item.is_placed && (legacy || (areaId !== null && item.area_id === areaId)),
  );
}
