import { ROOM_H, ROOM_W } from './config';
import type { PresenceMeta } from '../data/live';
import type { MovePacket } from './movement';

/** A previous visit's movement must never reposition the partner in the current room. */
export function acceptsAreaMove(
  value: unknown,
  context: {
    partner: PresenceMeta | null;
    activeAreaId: string | null;
    livingAreaId: string | null;
    expansionEnabled: boolean;
    lastTimestamp: number;
  },
): value is MovePacket {
  if (!value || typeof value !== 'object' || !context.partner) return false;
  const packet = value as MovePacket;
  const area = packet.area_id ?? (!context.expansionEnabled ? context.livingAreaId : null);
  return (
    packet.user_id === context.partner.user_id &&
    area === context.activeAreaId &&
    (!context.partner.view_epoch || packet.view_epoch === context.partner.view_epoch) &&
    Number.isFinite(packet.t) &&
    packet.t > context.lastTimestamp &&
    Number.isFinite(packet.x) &&
    packet.x >= 0 &&
    packet.x < ROOM_W &&
    Number.isFinite(packet.y) &&
    packet.y >= 0 &&
    packet.y < ROOM_H &&
    ['up', 'down', 'left', 'right'].includes(packet.dir) &&
    ['idle', 'run'].includes(packet.anim)
  );
}
