import type { Dir } from './movement';
import type { PetAnim } from './pets';

/** What the pet host broadcasts about each pet (about twice a second). */
export type PetState = {
  id: string;
  x: number;
  y: number;
  dir: Dir;
  anim: PetAnim;
  sleeping: boolean;
};
export type PetsPacket = { host: string; pets: PetState[]; t: number; area_id?: string | null };
