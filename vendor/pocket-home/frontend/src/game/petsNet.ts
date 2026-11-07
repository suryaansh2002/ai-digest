import type { Dir } from './movement';
import type { PetAnim } from './pets';
import { ROOM_COLS, ROOM_ROWS, ROOM_W, ROOM_H, WALL_ROWS } from './config';

/** What the pet host broadcasts about each pet (about twice a second). */
export type PetState = {
  id: string;
  x: number;
  y: number;
  dir: Dir;
  anim: PetAnim;
  sleeping: boolean;
  /** Bouncing about. Optional: apps from before pets could play never send it. */
  playing?: boolean;
  /** Holding a caught ball on the way back to the thrower. Optional for the same reason. */
  carrying?: boolean;
};
/** A moment between a person and a pet, shown on both phones: a pat, or a ball thrown to a tile. */
export type PetFx = {
  kind: 'pet' | 'ball';
  pet_id: string;
  by: string;
  t: number;
  tile?: { x: number; y: number };
  /** Optional for older clients; throw origin or the person the patted pet faces. */
  from?: { x: number; y: number };
  area_id?: string | null;
};
/**
 * Whether a received effect should be shown: it must be well formed, come from your partner (not an echo
 * or a stranger) and be about the living area (or carry no area from an older app while the house is legacy).
 */
export function acceptPetFx(
  fx: PetFx | null | undefined,
  partnerId: string | undefined,
  livingAreaId: string | null,
  legacy: boolean,
): fx is PetFx {
  if (!fx || (fx.kind !== 'pet' && fx.kind !== 'ball')) return false;
  if (typeof fx.pet_id !== 'string' || !partnerId || fx.by !== partnerId) return false;
  if (!Number.isFinite(fx.t)) return false;
  if (fx.kind === 'ball') {
    if (
      !fx.tile ||
      !Number.isInteger(fx.tile.x) ||
      !Number.isInteger(fx.tile.y) ||
      fx.tile.x < 0 ||
      fx.tile.x >= ROOM_COLS ||
      fx.tile.y < WALL_ROWS ||
      fx.tile.y >= ROOM_ROWS
    )
      return false;
  }
  if (
    fx.from !== undefined &&
    (!fx.from ||
      !Number.isFinite(fx.from.x) ||
      !Number.isFinite(fx.from.y) ||
      fx.from.x < 0 ||
      fx.from.x >= ROOM_W ||
      fx.from.y < 0 ||
      fx.from.y >= ROOM_H)
  )
    return false;
  return fx.area_id === livingAreaId || (legacy && fx.area_id === undefined);
}

export type PetsPacket = { host: string; pets: PetState[]; t: number; area_id?: string | null };
