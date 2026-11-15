import { create } from 'zustand';
import { CATALOG_BY_KEY, type Rotation } from '../game/catalog';
import { useOnline } from '../lib/online';
import { supabase } from './supabase';
import { refreshRoom, useSession } from './session';
import { useAreas } from './areas';
import { canMutateHouse, houseScope, READ_ONLY_HINT } from './readiness';
import { furnitureContract, validItemPose } from './furnitureContract';
import { checkPlacement } from '../game/placementGuard';
import { objectContract, validObjectState } from './objectContract';
import { mergeItemRows, restoreItemPlacement } from './itemVersions';

export type Item = {
  id: string;
  room_id: string;
  item_key: string;
  is_placed: boolean;
  tile_x: number | null;
  tile_y: number | null;
  flipped: boolean;
  area_id: string | null;
  /** Missing only on pre-0021 schema rows; modern boundaries validate both fields. */
  rotation?: Rotation;
  placement_version?: number;
  /** These arrive together on object-contract servers; never default partial rows. */
  is_on?: boolean;
  media_key?: string | null;
  state_version?: number;
  /** Bought at (and, for pieces bought after 0023, what was paid). Absent on older schemas. */
  created_at?: string;
  purchase_price?: number;
};

type ItemsState = {
  items: Item[];
  loaded: boolean;
  pending: Record<string, string>;
  unconfirmed: Record<string, string>;
  error: string | null;
  saveError: string | null;
};
export const useItems = create<ItemsState>(() => ({
  items: [],
  loaded: false,
  pending: {},
  unconfirmed: {},
  error: null,
  saveError: null,
}));
const editScope = () =>
  `${houseScope()}:${useAreas.getState().viewEpoch}:${useAreas.getState().activeAreaId}`;
export const itemBusy = (id: string | null) =>
  !!id &&
  [useItems.getState().pending[id], useItems.getState().unconfirmed[id]].some((scope) =>
    scope?.startsWith(`${houseScope()}:`),
  );

/** Plain-language messages for errors our RPCs raise. */
export function explainError(message: string) {
  if (message.includes('item_state_conflict'))
    return 'Your partner changed that object. Review its saved state and try again.';
  if (message.includes('invalid_object_media')) return 'That channel or track is not available.';
  if (message.includes('object_not_supported')) return 'That piece cannot be switched on.';
  if (message.includes('object_not_placed'))
    return 'Place that object in this room before using it.';
  if (message.includes('item_placement_conflict'))
    return 'Your partner changed that item. Check its position before trying again.';
  if (message.includes('furniture_client_update_required'))
    return 'Refresh the app before editing this house.';
  if (message.includes('furniture_rotation_not_enabled'))
    return 'Turning furniture is paused for this house.';
  if (message.includes('item_not_found')) return 'That piece was already sold or removed.';
  if (message.includes('item_not_sellable')) return "That piece can't be sold back.";
  if (message.includes('item_must_be_stored')) return 'Store it in your inventory first.';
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
    const { data, error } = await query.abortSignal(AbortSignal.timeout(10000));
    if (error) throw error;
    if (!Array.isArray(data) || data.some((row) => row.room_id !== roomId))
      throw new Error('Invalid inventory');
    const contract = furnitureContract(useSession.getState().room);
    // An item this app version has never heard of (your partner's newer app bought it) is left out rather
    // than failing the whole house; everything else that does not validate still fails the read.
    const known = (data as Item[]).filter((item) => CATALOG_BY_KEY[item.item_key]);
    const objects = objectContract(useSession.getState().room);
    if (
      contract === 'invalid' ||
      objects === 'invalid' ||
      known.some(
        (item) =>
          !validItemPose(item, contract === 'modern') ||
          !validObjectState(item, objects === 'modern'),
      )
    )
      throw new Error('Invalid furniture pose. Refresh the app to load this house.');
    for (const item of known) items.set(item.id, item);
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
    const current = useItems.getState().items;
    useItems.setState({
      items: data.map((row) => {
        const existing = current.find((item) => item.id === row.id);
        return existing ? mergeItemRows(existing, row) : row;
      }),
      loaded: true,
      error: null,
      unconfirmed: {},
    });
  } catch {
    if (houseScope() === scope)
      useItems.setState({ error: 'Furniture could not be refreshed. Try reconnecting.' });
  }
}

/** Applies a realtime change (insert/update/delete) from the other person or from us. */
export function applyItemChange(
  kind: 'INSERT' | 'UPDATE' | 'DELETE',
  row: Partial<Item> & { id: string },
) {
  useItems.setState((s) => {
    if (kind === 'DELETE') return { items: s.items.filter((i) => i.id !== row.id) };
    if (row.item_key !== undefined && !CATALOG_BY_KEY[row.item_key]) return s; // newer than this app
    const existing = s.items.find((item) => item.id === row.id);
    const modern =
      furnitureContract(useSession.getState().room) === 'modern' ||
      existing?.placement_version !== undefined;
    // Modern realtime records are complete rows. Partial/malformed records cannot reset a pose.
    if (
      (modern && !validItemPose(row as Item, true)) ||
      (!modern && !validItemPose({ ...existing, ...row } as Item, false)) ||
      objectContract(useSession.getState().room) === 'invalid' ||
      !validObjectState(
        row as Item,
        objectContract(useSession.getState().room) === 'modern' ||
          existing?.state_version !== undefined,
      )
    )
      return { error: 'Furniture could not be read. Refresh the app to load this house.' };
    const full = (modern ? row : { ...existing, ...row }) as Item;
    if (existing && (existing.room_id !== full.room_id || existing.item_key !== full.item_key))
      return { error: 'Furniture identity changed. Reconnect to refresh it.' };
    const merged = existing ? mergeItemRows(existing, full) : full;
    if (merged === existing) return s;
    const exists = s.items.some((i) => i.id === full.id);
    return {
      items: exists ? s.items.map((i) => (i.id === full.id ? merged : i)) : [...s.items, merged],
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

const WEEK_MS = 7 * 24 * 60 * 60 * 1000;

/**
 * What the store pays for a stored piece: the full price in the first week after buying, then 1 coin less
 * for every further full week, but never less than half of what was paid (rounded up). Mirrors `item_sell_value` (migration 0023), which is the
 * one that counts. Null when the piece cannot be sold back (placed, or free with no Shop price, or not furniture).
 */
export function sellValue(item: Item, now = Date.now()): number | null {
  const entry = CATALOG_BY_KEY[item.item_key];
  if (entry?.kind !== 'furniture' && entry?.kind !== 'decor') return null;
  if (item.is_placed) return null;
  // A free starter piece has no price paid: it sells for its full Shop price, with no depreciation.
  if (!item.purchase_price) return entry.starter && entry.price > 0 ? entry.price : null;
  if (!item.created_at) return null;
  const weeks = Math.floor((now - Date.parse(item.created_at)) / WEEK_MS);
  if (!Number.isFinite(weeks)) return null;
  return Math.max(Math.ceil(item.purchase_price / 2), item.purchase_price - Math.max(0, weeks));
}

/** Sells a stored piece back through the server (one atomic step). Returns an error message or the refund. */
export async function sellItem(
  roomId: string,
  itemId: string,
): Promise<{ error: string; refund?: undefined } | { error: null; refund: number }> {
  if (!canMutateHouse(roomId)) return { error: READ_ONLY_HINT };
  const userId = useSession.getState().profile?.id;
  const scope = houseScope();
  const { data, error } = await supabase.rpc('sell_item', { p_room: roomId, p_item: itemId });
  if (error) {
    // The other person may have sold it already: look again rather than leave a ghost in the list.
    if (error.message.includes('item_not_found')) void fetchItems(roomId);
    return { error: explainError(error.message) };
  }
  if (
    houseScope() !== scope ||
    useSession.getState().room?.id !== roomId ||
    useSession.getState().profile?.id !== userId
  )
    return { error: READ_ONLY_HINT };
  applyItemChange('DELETE', { id: itemId });
  void refreshRoom(roomId); // the refund also arrives via realtime; this just makes it instant
  return { error: null, refund: Number(data) };
}

/**
 * Move / flip / store / place. Updates the screen first, then saves; if the save fails we put
 * the old values back only while they still belong to this operation. Modern saves use CAS.
 */
export async function updateItem(
  id: string,
  patch: Partial<Pick<Item, 'is_placed' | 'tile_x' | 'tile_y' | 'flipped' | 'rotation'>>,
  expectedVersion?: number,
): Promise<boolean> {
  if (!useOnline.getState().online || !canMutateHouse()) return false;
  const before = useItems.getState().items.find((i) => i.id === id);
  if (!before || itemBusy(id)) return false;
  if (expectedVersion !== undefined && before.placement_version !== expectedVersion) {
    useItems.setState({ saveError: explainError('item_placement_conflict') });
    return false;
  }
  const area = useAreas.getState().activeAreaId;
  const userId = useSession.getState().profile?.id;
  const scope = editScope();
  const room = useSession.getState().room;
  const contract = furnitureContract(room);
  if (
    contract === 'invalid' ||
    !validItemPose(before, contract === 'modern') ||
    objectContract(room) === 'invalid' ||
    !validObjectState(before, objectContract(room) === 'modern')
  )
    return false;
  const modern = contract === 'modern';
  if (!modern && (before.rotation ?? patch.rotation ?? 0) !== 0) return false;
  if (before.is_placed && before.area_id !== area) return false;
  // A row from before migration 0021 has no pose columns. The editor's draft always carries rotation 0,
  // and merging that in would make the row look half-migrated (a rotation but no version) and be refused.
  const { rotation: draftRotation, ...withoutRotation } = patch;
  const change =
    !modern && !('rotation' in before) && draftRotation === 0 ? withoutRotation : patch;
  const optimistic = {
    ...before,
    ...change,
    area_id: patch.is_placed === false ? null : patch.is_placed === true ? area : before.area_id,
  };
  if (!validItemPose(optimistic, modern)) return false;
  if ((optimistic.rotation ?? 0) !== (before.rotation ?? 0) && !room?.furniture_rotation_enabled)
    return false;
  if (
    modern &&
    optimistic.is_placed &&
    (patch.rotation !== undefined ||
      patch.tile_x !== undefined ||
      patch.tile_y !== undefined ||
      patch.is_placed === true)
  ) {
    const verdict = checkPlacement(optimistic);
    if (!verdict.ok) {
      useItems.setState({ saveError: verdict.reason });
      return false;
    }
  }
  useItems.setState((s) => ({
    pending: { ...s.pending, [id]: scope },
    saveError: null,
    items: s.items.map((i) => (i.id === id ? optimistic : i)),
  }));
  const args = {
    p_room: before.room_id,
    p_item: id,
    p_area: optimistic.area_id,
    p_is_placed: optimistic.is_placed,
    p_tile_x: optimistic.tile_x,
    p_tile_y: optimistic.tile_y,
    p_flipped: optimistic.flipped,
  };
  const current = () =>
    scope === editScope() &&
    useSession.getState().room?.id === before.room_id &&
    useSession.getState().profile?.id === userId;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const { data, error } = await (
      modern
        ? supabase.rpc('set_item_placement_v2', {
            ...args,
            p_rotation: optimistic.rotation,
            p_expected_version: before.placement_version,
          })
        : supabase.rpc('set_item_placement', args)
    ).abortSignal(controller.signal);
    if (!current()) {
      if (
        useSession.getState().room?.id === before.room_id &&
        useSession.getState().profile?.id === userId
      ) {
        useItems.setState((s) => ({
          items: s.items.map((item) =>
            item.id === id ? restoreItemPlacement(item, optimistic, before) : item,
          ),
          unconfirmed: { ...s.unconfirmed, [id]: scope },
        }));
        await fetchItems(before.room_id);
      }
      return false;
    }
    if (
      error ||
      (modern &&
        (!data ||
          data.id !== id ||
          data.room_id !== before.room_id ||
          !validItemPose(data as Item, true) ||
          !validObjectState(data as Item, objectContract(room) === 'modern') ||
          !(['is_placed', 'area_id', 'tile_x', 'tile_y', 'flipped', 'rotation'] as const).every(
            (key) => data[key] === optimistic[key],
          ) ||
          data.placement_version < before.placement_version!))
    ) {
      useItems.setState((s) => ({
        items: s.items.map((i) => (i.id === id ? restoreItemPlacement(i, optimistic, before) : i)),
      }));
      useItems.setState((s) => ({
        saveError: explainError(error?.message ?? ''),
        unconfirmed: modern ? { ...s.unconfirmed, [id]: scope } : s.unconfirmed,
      }));
      if (modern) await fetchItems(before.room_id); // reconcile uncertainty, never retry or downgrade
      return false;
    }
    if (data && useItems.getState().items.some((item) => item.id === id))
      useItems.setState((s) => ({
        items: s.items.map((item) => (item.id === id ? mergeItemRows(item, data as Item) : item)),
      }));
    return true;
  } catch {
    if (
      useSession.getState().room?.id === before.room_id &&
      useSession.getState().profile?.id === userId
    ) {
      useItems.setState((s) => ({
        items: s.items.map((item) =>
          item.id === id ? restoreItemPlacement(item, optimistic, before) : item,
        ),
        unconfirmed: modern ? { ...s.unconfirmed, [id]: scope } : s.unconfirmed,
        saveError: 'The save could not be confirmed. Reconnecting will refresh it.',
      }));
      if (modern) await fetchItems(before.room_id);
    }
    return false;
  } finally {
    clearTimeout(timer);
    // A later login/area operation may already own this key.
    if (useItems.getState().pending[id] === scope)
      useItems.setState((s) => ({
        pending: Object.fromEntries(Object.entries(s.pending).filter(([key]) => key !== id)),
      }));
  }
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
