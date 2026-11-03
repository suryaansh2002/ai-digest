import { create } from 'zustand';
import { CATALOG_BY_KEY } from '../game/catalog';
import { useOnline } from '../lib/online';
import { supabase } from './supabase';
import { refreshRoom, useSession } from './session';
import { useAreas } from './areas';
import { canMutateHouse, houseScope, READ_ONLY_HINT } from './readiness';

export type Item = {
  id: string;
  room_id: string;
  item_key: string;
  is_placed: boolean;
  tile_x: number | null;
  tile_y: number | null;
  flipped: boolean;
  area_id: string | null;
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

export async function readInventoryPages(roomId: string, pageSize = 500): Promise<Item[]> {
  const items = new Map<string, Item>();
  let cursor: string | null = null;
  for (;;) {
    let query = supabase
      .from('items')
      .select('*')
      .eq('room_id', roomId)
      .order('id')
      .limit(pageSize);
    if (cursor) query = query.gt('id', cursor);
    const { data, error } = await query;
    if (error) throw error;
    if (!Array.isArray(data) || data.some((row) => row.room_id !== roomId))
      throw new Error('Invalid inventory');
    for (const item of data as Item[]) items.set(item.id, item);
    if (data.length < pageSize) return [...items.values()];
    const next = (data as Item[]).at(-1)!.id;
    if (cursor === next) throw new Error('Inventory pagination did not advance');
    cursor = next;
  }
}

export async function fetchItems(roomId: string, retries = 0): Promise<void> {
  const scope = houseScope();
  const before = useItems.getState().items;
  try {
    const data = await readInventoryPages(roomId);
    if (houseScope() !== scope || useSession.getState().room?.id !== roomId) return;
    // Realtime/local mutations won the race; do not overwrite them with an older read.
    if (useItems.getState().items !== before) {
      if (retries < 2) await fetchItems(roomId, retries + 1);
      return;
    }
    useItems.setState({ items: data, loaded: true });
  } catch {
    /* retain existing inventory; reconnect retries */
  }
}

/** Applies a realtime change (insert/update/delete) from the other person or from us. */
export function applyItemChange(
  kind: 'INSERT' | 'UPDATE' | 'DELETE',
  row: Partial<Item> & { id: string },
) {
  useItems.setState((s) => {
    if (kind === 'DELETE') return { items: s.items.filter((i) => i.id !== row.id) };
    const full = row as Item;
    const exists = s.items.some((i) => i.id === full.id);
    return {
      items: exists
        ? s.items.map((i) => (i.id === full.id ? { ...i, ...full } : i))
        : [...s.items, full],
    };
  });
}

/** Buys through the server (atomic coin spend). Returns an error message or null. */
export async function buyItem(roomId: string, key: string): Promise<string | null> {
  if (!canMutateHouse(roomId)) return READ_ONLY_HINT;
  const userId = useSession.getState().profile?.id;
  const scope = houseScope();
  const { data, error } = await supabase.rpc('buy_item', { p_room: roomId, p_item_key: key });
  if (error) return explainError(error.message);
  if (
    houseScope() !== scope ||
    useSession.getState().room?.id !== roomId ||
    useSession.getState().profile?.id !== userId
  )
    return READ_ONLY_HINT;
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
  if (!useOnline.getState().online || !canMutateHouse()) return false;
  const before = useItems.getState().items.find((i) => i.id === id);
  if (!before) return false;
  const area = useAreas.getState().activeAreaId;
  const userId = useSession.getState().profile?.id;
  const scope = houseScope();
  if (before.is_placed && before.area_id !== area) return false;
  const optimistic = {
    ...before,
    ...patch,
    area_id: patch.is_placed === false ? null : patch.is_placed === true ? area : before.area_id,
  };
  useItems.setState((s) => ({ items: s.items.map((i) => (i.id === id ? optimistic : i)) }));
  const { data, error } = await supabase.rpc('set_item_placement', {
    p_room: before.room_id,
    p_item: id,
    p_area: optimistic.area_id,
    p_is_placed: optimistic.is_placed,
    p_tile_x: optimistic.tile_x,
    p_tile_y: optimistic.tile_y,
    p_flipped: optimistic.flipped,
  });
  if (
    scope !== houseScope() ||
    useSession.getState().room?.id !== before.room_id ||
    useSession.getState().profile?.id !== userId
  )
    return false;
  if (error) {
    useItems.setState((s) => ({ items: s.items.map((i) => (i === optimistic ? before : i)) }));
    return false;
  }
  if (data && useItems.getState().items.find((item) => item.id === id) === optimistic)
    applyItemChange('UPDATE', data as Item);
  return true;
}

/** Wall/floor swap for both people (free). Optimistic, rolled back on error. */
export async function setRoomTheme(
  roomId: string,
  patch: { wall_key?: string; floor_key?: string },
) {
  const a = useAreas.getState();
  if (!canMutateHouse(roomId) || a.activeAreaId !== a.livingAreaId) return false;
  const before = useSession.getState().room;
  if (!before) return false;
  const scope = houseScope();
  const optimistic = { ...before, ...patch };
  useSession.setState({ room: optimistic });
  const { error } = await supabase.from('rooms').update(patch).eq('id', roomId);
  if (scope !== houseScope()) return false;
  if (error) {
    if (useSession.getState().room === optimistic) useSession.setState({ room: before });
    return false;
  }
  return true;
}

export const priceOf = (key: string) => CATALOG_BY_KEY[key]?.price ?? 0;
