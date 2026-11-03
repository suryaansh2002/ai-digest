import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  applyItemChange,
  buyItem,
  fetchItems,
  readInventoryPages,
  setRoomTheme,
  updateItem,
  useItems,
} from '../src/data/items';
import { useSession } from '../src/data/session';
import { useOnline } from '../src/lib/online';
import { supabase } from '../src/data/supabase';
import { makeItem } from './fixtures/data';
import { makeProfile, makeRoom } from './fixtures/room';
import { seedAreas } from './fixtures/areas';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

beforeEach(() => {
  useSession.setState({
    status: 'ready',
    room: makeRoom(),
    profile: makeProfile(),
    fromSnapshot: false,
  });
  seedAreas();
  useOnline.setState({ online: true });
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: null }, error: null });
});

it('refuses offline canvas/item mutations without an optimistic change or HTTP request', async () => {
  const item = makeItem();
  useItems.setState({ items: [item] });
  useOnline.setState({ online: false });
  expect(await updateItem(item.id, { tile_x: 8 })).toBe(false);
  expect(useItems.getState().items).toEqual([item]);
  expect(fetch).not.toHaveBeenCalled();
});

describe('inventory loading and realtime changes', () => {
  it('loads inventory across pages without assuming a fixed house size', async () => {
    const first = makeItem({ id: 'a' }),
      second = makeItem({ id: 'b' }),
      third = makeItem({ id: 'c' });
    const calls = mockHttp(({ url }) =>
      jsonResponse(url.searchParams.has('id') ? [third] : [first, second]),
    );
    expect(await readInventoryPages(makeRoom().id, 2)).toEqual([first, second, third]);
    expect(calls[1].url.searchParams.get('id')).toBe('gt.b');
  });
  it('preserves a partner update when an older optimistic request is rejected', async () => {
    const item = makeItem();
    useItems.setState({ items: [item] });
    const response = deferred<Response>();
    mockHttp(() => response.promise);
    const update = updateItem(item.id, { tile_x: 8 });
    applyItemChange('UPDATE', { ...item, tile_x: 12 });
    response.resolve(apiError());
    expect(await update).toBe(false);
    expect(useItems.getState().items[0].tile_x).toBe(12);
  });
  it('does not restore inventory from a previous login response', async () => {
    const response = deferred<Response>();
    mockHttp(() => response.promise);
    const request = fetchItems(makeRoom().id);
    useSession.setState({ profile: makeProfile({ id: 'new-user' }) });
    response.resolve(jsonResponse([makeItem()]));
    await request;
    expect(useItems.getState().items).toEqual([]);
  });
  it('loads only the requested room and marks the inventory ready', async () => {
    const item = makeItem();
    const calls = mockHttp(() => jsonResponse([item]));
    await fetchItems(item.room_id);
    expect(calls[0].url.searchParams.get('room_id')).toBe(`eq.${item.room_id}`);
    expect(useItems.getState()).toMatchObject({ items: [item], loaded: true });
  });

  it('preserves the saved inventory when a refresh fails', async () => {
    const item = makeItem();
    useItems.setState({ items: [item], loaded: true });
    mockHttp(() => apiError());
    await fetchItems(item.room_id);
    expect(useItems.getState()).toMatchObject({ items: [item], loaded: true });
  });

  it('deduplicates inserts, merges partial updates and removes deleted items', () => {
    const item = makeItem();
    applyItemChange('INSERT', item);
    applyItemChange('INSERT', item);
    applyItemChange('UPDATE', { id: item.id, flipped: true });
    expect(useItems.getState().items).toEqual([{ ...item, flipped: true }]);
    applyItemChange('DELETE', { id: item.id });
    expect(useItems.getState().items).toEqual([]);
  });
});

describe('purchases and optimistic room edits', () => {
  it('adds a purchased item and refreshes the server-owned wallet', async () => {
    const item = makeItem({ is_placed: false });
    const room = makeRoom({ coins: 185 });
    useSession.setState({ room: makeRoom() });
    mockHttp(({ url, body }) => {
      if (url.pathname.endsWith('/rpc/buy_item')) {
        expect(body).toEqual({ p_room: room.id, p_item_key: 'stool' });
        return jsonResponse(item);
      }
      if (url.pathname.endsWith('/rooms')) return jsonResponse(room);
      throw new Error(`Unexpected request: ${url}`);
    });
    expect(await buyItem(room.id, 'stool')).toBeNull();
    expect(useItems.getState().items).toEqual([item]);
    await vi.waitFor(() => expect(useSession.getState().room?.coins).toBe(185));
  });

  it('keeps coins and inventory unchanged when a purchase is refused', async () => {
    const room = makeRoom();
    useSession.setState({ room });
    mockHttp(() => apiError('not enough coins'));
    expect(await buyItem(room.id, 'stool')).toBe("You don't have enough coins.");
    expect(useItems.getState().items).toEqual([]);
    expect(useSession.getState().room).toEqual(room);
  });

  it.each([true, false])(
    'shows an edit immediately and commits or rolls it back (success=%s)',
    async (success) => {
      const item = makeItem();
      const other = makeItem({ id: 'other-item' });
      useItems.setState({ items: [item, other] });
      const response = deferred<Response>();
      const calls = mockHttp(() => response.promise);
      const pending = updateItem(item.id, { tile_x: 8, flipped: true });
      expect(useItems.getState().items[0]).toEqual({ ...item, tile_x: 8, flipped: true });
      response.resolve(success ? new Response(null, { status: 204 }) : apiError());
      expect(await pending).toBe(success);
      expect(useItems.getState().items).toEqual([
        success ? { ...item, tile_x: 8, flipped: true } : item,
        other,
      ]);
      expect(calls[0].url.pathname).toMatch(/rpc\/set_item_placement$/);
      expect(calls[0].body).toMatchObject({
        p_item: item.id,
        p_area: item.area_id,
        p_tile_x: 8,
        p_flipped: true,
      });
    },
  );

  it('does not send edits for unknown inventory items', async () => {
    expect(await updateItem('missing', { flipped: true })).toBe(false);
    expect(fetch).not.toHaveBeenCalled();
  });

  it.each([true, false])('commits or rolls back a wall change (success=%s)', async (success) => {
    const room = makeRoom();
    useSession.setState({ room });
    const response = deferred<Response>();
    mockHttp(() => response.promise);
    const pending = setRoomTheme(room.id, { wall_key: 'wall_mint' });
    expect(useSession.getState().room?.wall_key).toBe('wall_mint');
    response.resolve(success ? new Response(null, { status: 204 }) : apiError());
    expect(await pending).toBe(success);
    expect(useSession.getState().room).toEqual(success ? { ...room, wall_key: 'wall_mint' } : room);
  });

  it('does not send a theme update without a loaded room', async () => {
    expect(await setRoomTheme('missing', { wall_key: 'wall_mint' })).toBe(false);
    expect(fetch).not.toHaveBeenCalled();
  });
});
