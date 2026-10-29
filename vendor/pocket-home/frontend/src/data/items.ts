import { create } from 'zustand';
import { CATALOG_BY_KEY } from '../game/catalog';
import { supabase } from './supabase';
import { useSession } from './session';
import type { Room } from './types';

export type Item = {
  id: string;
  room_id: string;
  item_key: string;
  is_placed: boolean;
  tile_x: number | null;
  tile_y: number | null;
  flipped: boolean;
};

type ItemsState = { items: Item[]; loaded: boolean };
export const useItems = create<ItemsState>(() => ({ items: [], loaded: false }));

/** Plain-language messages for errors our RPCs raise. */
export function explainError(message: string) {
  if (message.includes('not enough coins')) return "You don't have enough coins.";
  if (message.includes('item not available')) return "That item isn't for sale.";
  if (message.includes('not a member')) return "You're not in this room.";
  return 'Something went wrong. Please try again.';
}

export async function fetchItems(roomId: string) {
  const { data, error } = await supabase.from('items').select('*').eq('room_id', roomId);
  if (!error && data) useItems.setState({ items: data as Item[], loaded: true });
}

/** Applies a realtime change (insert/update/delete) from the other person or from us. */
export function applyItemChange(kind: 'INSERT' | 'UPDATE' | 'DELETE', row: Partial<Item> & { id: string }) {
  useItems.setState((s) => {
    if (kind === 'DELETE') return { items: s.items.filter((i) => i.id !== row.id) };
    const full = row as Item;
    const exists = s.items.some((i) => i.id === full.id);
    return { items: exists ? s.items.map((i) => (i.id === full.id ? { ...i, ...full } : i)) : [...s.items, full] };
  });
}

async function refreshRoom(roomId: string) {
  const { data } = await supabase.from('rooms').select('*').eq('id', roomId).single();
  if (data) useSession.setState({ room: data as Room });
}

/** Buys through the server (atomic coin spend). Returns an error message or null. */
export async function buyItem(roomId: string, key: string): Promise<string | null> {
  const { data, error } = await supabase.rpc('buy_item', { p_room: roomId, p_item_key: key });
  if (error) return explainError(error.message);
  applyItemChange('INSERT', data as Item);
  void refreshRoom(roomId); // coins also arrive via realtime; this just makes it instant
  return null;
}

/**
 * Move / flip / store / place. Updates the screen first, then saves; if the save fails we put
 * the old values back (spec 7.4: optimistic update with rollback). Last write wins.
 */
export async function updateItem(
  id: string,
  patch: Partial<Pick<Item, 'is_placed' | 'tile_x' | 'tile_y' | 'flipped'>>,
): Promise<boolean> {
  const before = useItems.getState().items.find((i) => i.id === id);
  if (!before) return false;
  useItems.setState((s) => ({ items: s.items.map((i) => (i.id === id ? { ...i, ...patch } : i)) }));
  const { error } = await supabase.from('items').update(patch).eq('id', id);
  if (error) {
    useItems.setState((s) => ({ items: s.items.map((i) => (i.id === id ? before : i)) }));
    return false;
  }
  return true;
}

/** Wall/floor swap for both people (free). Optimistic, rolled back on error. */
export async function setRoomTheme(roomId: string, patch: { wall_key?: string; floor_key?: string }) {
  const before = useSession.getState().room;
  if (!before) return false;
  useSession.setState({ room: { ...before, ...patch } });
  const { error } = await supabase.from('rooms').update(patch).eq('id', roomId);
  if (error) {
    useSession.setState({ room: before });
    return false;
  }
  return true;
}

export const priceOf = (key: string) => CATALOG_BY_KEY[key]?.price ?? 0;
