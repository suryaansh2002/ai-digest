import type { Item } from './items';
import type { Room } from './types';
import { OBJECT_DEFINITIONS, validObjectMedia } from '../game/objectDefinitions';

export function objectContract(room: Room | null): 'legacy' | 'modern' | 'invalid' {
  if (!room) return 'invalid';
  return !Object.hasOwn(room, 'object_contract_version')
    ? 'legacy'
    : room.object_contract_version === 1
      ? 'modern'
      : 'invalid';
}

export function validObjectState(item: Item, required: boolean): boolean {
  const fields = ['is_on', 'media_key', 'state_version'] as const;
  if (!item || typeof item !== 'object') return false;
  if (!required && fields.every((key) => !Object.hasOwn(item, key))) return true;
  return (
    typeof item.is_on === 'boolean' &&
    Object.hasOwn(item, 'media_key') &&
    Number.isInteger(item.state_version) &&
    item.state_version! >= 0 &&
    item.state_version! <= 2147483647 &&
    validObjectMedia(item.item_key, item.media_key) &&
    (!item.is_on || (item.is_placed && OBJECT_DEFINITIONS[item.item_key]?.action === 'toggle'))
  );
}

export function acceptObjectRoom(next: Room, previous: Room | null): boolean {
  return (
    objectContract(next) !== 'invalid' &&
    !(
      previous?.id === next.id &&
      objectContract(previous) === 'modern' &&
      objectContract(next) !== 'modern'
    )
  );
}
