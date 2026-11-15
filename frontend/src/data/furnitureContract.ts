import type { Room } from './types';
import type { Item } from './items';
import { CATALOG_BY_KEY } from '../game/catalog';
import { resolveOwnedItemPose } from '../game/itemPose';
import { acceptObjectRoom } from './objectContract';

/** A select('*') room response explicitly distinguishes old and current schemas. */
export function furnitureContract(room: Room | null): 'legacy' | 'modern' | 'invalid' {
  if (!room) return 'invalid';
  if (!('furniture_rotation_enabled' in room) && !('furniture_contract_version' in room))
    return 'legacy';
  return typeof room.furniture_rotation_enabled === 'boolean' &&
    (room.furniture_contract_version === 1 || room.furniture_contract_version === 2) &&
    (!room.furniture_rotation_enabled || room.furniture_contract_version === 2)
    ? 'modern'
    : 'invalid';
}

/** Validate before a row can enter the renderer, snapshot or version merge. */
export function validItemPose(item: Item, modern: boolean): boolean {
  if (!item || typeof item !== 'object') return false;
  const hasPose = 'rotation' in item || 'placement_version' in item;
  if (modern || hasPose) {
    if (
      typeof item.id !== 'string' ||
      typeof item.room_id !== 'string' ||
      typeof item.item_key !== 'string' ||
      typeof item.is_placed !== 'boolean' ||
      typeof item.flipped !== 'boolean' ||
      !(item.tile_x === null || Number.isInteger(item.tile_x)) ||
      !(item.tile_y === null || Number.isInteger(item.tile_y)) ||
      !(item.area_id === null || typeof item.area_id === 'string') ||
      ![0, 90, 180, 270].includes(item.rotation as number) ||
      !Number.isInteger(item.placement_version) ||
      item.placement_version! < 0 ||
      item.placement_version! > 2147483647
    )
      return false;
    try {
      const entry = CATALOG_BY_KEY[item.item_key];
      if (!entry) return false;
      if (entry.placement || item.rotation !== 0) resolveOwnedItemPose(entry, item);
    } catch {
      return false;
    }
  }
  return true;
}

/** A delayed wallet/read response must never downgrade the sticky required contract. */
export function acceptFurnitureRoom(next: Room, previous: Room | null): boolean {
  return (
    acceptObjectRoom(next, previous) &&
    furnitureContract(next) !== 'invalid' &&
    !(
      previous?.id === next.id &&
      previous.furniture_contract_version === 2 &&
      next.furniture_contract_version !== 2
    ) &&
    !(
      previous?.id === next.id &&
      furnitureContract(previous) === 'modern' &&
      furnitureContract(next) === 'legacy'
    )
  );
}
