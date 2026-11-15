import type { Item } from './items';

const PLACEMENT = [
  'is_placed',
  'area_id',
  'tile_x',
  'tile_y',
  'flipped',
  'rotation',
  'placement_version',
] as const;
const OBJECT = ['is_on', 'media_key', 'state_version'] as const;

function copyGroup(target: Item, source: Item, keys: readonly (keyof Item)[]): Item {
  const result = { ...target } as unknown as Record<string, unknown>;
  for (const key of keys) {
    if (Object.hasOwn(source, key)) result[key] = source[key];
    else delete result[key]; // Absence is meaningful on old schemas.
  }
  return result as unknown as Item;
}

/** Never let either revision group overwrite newer data in the other group. */
export function mergeItemRows(existing: Item, incoming: Item): Item {
  if (
    existing.id !== incoming.id ||
    existing.room_id !== incoming.room_id ||
    existing.item_key !== incoming.item_key
  )
    throw new Error('Furniture identity changed');
  let result = { ...existing, ...incoming };
  if (
    existing.placement_version !== undefined &&
    (incoming.placement_version === undefined ||
      incoming.placement_version <= existing.placement_version)
  )
    result = copyGroup(result, existing, PLACEMENT);
  if (
    existing.state_version !== undefined &&
    (incoming.state_version === undefined || incoming.state_version <= existing.state_version)
  )
    result = copyGroup(result, existing, OBJECT);
  return Object.keys(result).length === Object.keys(existing).length &&
    (Object.keys(result) as (keyof Item)[]).every((key) => result[key] === existing[key])
    ? existing
    : result;
}

/** Roll back only our unchanged optimistic placement, keeping confirmed power/media. */
export function restoreItemPlacement(current: Item, optimistic: Item, before: Item): Item {
  return PLACEMENT.every((key) => current[key] === optimistic[key])
    ? copyGroup(current, before, PLACEMENT)
    : current;
}
