import { create } from 'zustand';
import type { SeatClaim } from '../game/furnitureProtocol';

export type PresenceMeta = {
  user_id: string;
  display_name: string;
  character_key: string;
  accent_color: string;
  area_id?: string | null;
  view_epoch?: string;
  furniture_version?: number;
  furniture_connection?: string;
  furniture_active?: boolean;
  furniture_claim?: SeatClaim | null;
};

export type Connection = 'connecting' | 'connected' | 'reconnecting';

type LiveState = {
  partner: PresenceMeta | null; // set only while the partner is online
  connection: Connection;
};

/** Live room state pushed in by the realtime layer; React and Phaser both read it. */
export const useLive = create<LiveState>(() => ({ partner: null, connection: 'connecting' }));
