import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import {
  applyItemChange,
  fetchItems,
  itemBusy,
  readInventoryPages,
  updateItem,
  useItems,
} from '../src/data/items';
import { useSession } from '../src/data/session';
import { useAreas } from '../src/data/areas';
import { useOnline } from '../src/lib/online';
import { supabase } from '../src/data/supabase';
import { acceptFurnitureRoom, furnitureContract } from '../src/data/furnitureContract';
import { registerPlacementGuard } from '../src/game/placementGuard';
import { makeItem } from './fixtures/data';
import { makeProfile, makeRoom } from './fixtures/room';
import { seedAreas } from './fixtures/areas';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

const sofa = (overrides = {}) =>
  makeItem({ item_key: 'sofa_cozy_rose', rotation: 0, placement_version: 4, ...overrides });
let removeGuard: () => void;
beforeEach(() => {
  useSession.setState({
    status: 'ready',
    profile: makeProfile(),
    room: makeRoom({ furniture_contract_version: 2, furniture_rotation_enabled: true }),
    fromSnapshot: false,
  });
  seedAreas();
  useOnline.setState({ online: true });
  useItems.setState({ items: [sofa()], loaded: true });
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: null }, error: null });
  removeGuard = registerPlacementGuard(() => ({ ok: true }));
});
afterEach(() => removeGuard());

it('sends one absolute complete pose and expected version; serializes only that item', async () => {
  const response = deferred<Response>();
  const calls = mockHttp(() => response.promise);
  const save = updateItem('item-1', { rotation: 90, flipped: true });
  expect(itemBusy('item-1')).toBe(true);
  expect(await updateItem('item-1', { is_placed: false })).toBe(false);
  expect(itemBusy('other')).toBe(false);
  response.resolve(jsonResponse(sofa({ rotation: 90, flipped: true, placement_version: 5 })));
  expect(await save).toBe(true);
  expect(calls).toHaveLength(1);
  expect(calls[0].url.pathname).toMatch(/set_item_placement_v2$/);
  expect(calls[0].body).toEqual({
    p_room: makeRoom().id,
    p_item: 'item-1',
    p_area: sofa().area_id,
    p_is_placed: true,
    p_tile_x: 2,
    p_tile_y: 4,
    p_flipped: true,
    p_rotation: 90,
    p_expected_version: 4,
  });
  expect(useItems.getState().items[0]).toMatchObject({ rotation: 90, placement_version: 5 });
  expect(itemBusy('item-1')).toBe(false);
});

it('ignores older and equal-version echoes while preserving a newer partner pose over a late success', async () => {
  const response = deferred<Response>();
  mockHttp(() => response.promise);
  const save = updateItem('item-1', { rotation: 90 });
  applyItemChange('UPDATE', sofa());
  expect(useItems.getState().items[0].rotation).toBe(90);
  applyItemChange('UPDATE', sofa({ rotation: 180, placement_version: 6 }));
  applyItemChange('UPDATE', sofa({ rotation: 270, placement_version: 5 }));
  response.resolve(jsonResponse(sofa({ rotation: 90, placement_version: 5 })));
  await save;
  expect(useItems.getState().items[0]).toMatchObject({ rotation: 180, placement_version: 6 });
});

it.each([
  'item_placement_conflict',
  'network timeout',
  'Could not find the function public.set_item_placement_v2',
])('reconciles %s without retrying the target or falling back to legacy', async (error) => {
  const partner = sofa({ rotation: 180, placement_version: 6 });
  const calls = mockHttp(({ method }) =>
    method === 'POST' ? apiError(error) : jsonResponse([partner]),
  );
  expect(await updateItem('item-1', { rotation: 90 })).toBe(false);
  expect(calls.filter((call) => call.method === 'POST')).toHaveLength(1);
  expect(useItems.getState().items).toEqual([partner]);
});

it('blocks an uncertain item until a successful authenticated reconciliation', async () => {
  mockHttp(() => apiError('connection lost'));
  expect(await updateItem('item-1', { rotation: 90 })).toBe(false);
  expect(itemBusy('item-1')).toBe(true);
  expect(await updateItem('item-1', { rotation: 180 })).toBe(false);
  mockHttp(() => jsonResponse([sofa({ rotation: 90, placement_version: 5 })]));
  await fetchItems(makeRoom().id);
  expect(itemBusy('item-1')).toBe(false);
});

it('reconciles silently after an area switch without reporting the old action as successful', async () => {
  const response = deferred<Response>();
  mockHttp(({ method }) =>
    method === 'POST'
      ? response.promise
      : jsonResponse([sofa({ rotation: 90, placement_version: 5 })]),
  );
  const save = updateItem('item-1', { rotation: 90 });
  useAreas.setState({ activeAreaId: 'next-room', viewEpoch: 'next-view' });
  expect(itemBusy('item-1')).toBe(true);
  response.resolve(jsonResponse(sofa({ rotation: 90, placement_version: 5 })));
  expect(await save).toBe(false);
  expect(useItems.getState().items[0].placement_version).toBe(5);
});

it('does not restore previous login state from a delayed save', async () => {
  const response = deferred<Response>();
  mockHttp(() => response.promise);
  const save = updateItem('item-1', { rotation: 90 });
  useSession.setState({ profile: makeProfile({ id: 'another-person' }) });
  useItems.setState({ items: [] });
  response.resolve(jsonResponse(sofa({ rotation: 90, placement_version: 5 })));
  expect(await save).toBe(false);
  expect(useItems.getState().items).toEqual([]);
});

it('keeps an optimistic pose over an equal-version refresh, then accepts the acknowledged version', async () => {
  const response = deferred<Response>();
  mockHttp(({ method }) => (method === 'POST' ? response.promise : jsonResponse([sofa()])));
  const save = updateItem('item-1', { rotation: 90 });
  await fetchItems(makeRoom().id);
  expect(useItems.getState().items[0].rotation).toBe(90);
  response.resolve(jsonResponse(sofa({ rotation: 90, placement_version: 5 })));
  expect(await save).toBe(true);
  expect(useItems.getState().items[0].placement_version).toBe(5);
});

it('bounds a hanging save, reconciles a committed-but-unacknowledged pose, and never retries the target', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  let writes = 0;
  vi.mocked(fetch).mockImplementation(async (_input, init) => {
    if (init?.method === 'POST') {
      writes++;
      return new Promise<Response>((resolve) =>
        init.signal!.addEventListener('abort', () => resolve(apiError('request aborted'))),
      );
    }
    return jsonResponse([sofa({ rotation: 90, placement_version: 5 })]);
  });
  const save = updateItem('item-1', { rotation: 90 });
  await vi.advanceTimersByTimeAsync(12001);
  expect(await save).toBe(false);
  expect(writes).toBe(1);
  expect(useItems.getState().items[0]).toMatchObject({ rotation: 90, placement_version: 5 });
  expect(itemBusy('item-1')).toBe(false);
});

it('keeps a paused modern house on v2, allowing a flip but refusing a new direction', async () => {
  useSession.setState({
    room: makeRoom({ furniture_contract_version: 2, furniture_rotation_enabled: false }),
  });
  useItems.setState({ items: [sofa({ rotation: 90 })] });
  const calls = mockHttp(() =>
    jsonResponse(sofa({ rotation: 90, flipped: true, placement_version: 5 })),
  );
  expect(await updateItem('item-1', { rotation: 180 })).toBe(false);
  expect(await updateItem('item-1', { flipped: true })).toBe(true);
  expect(calls[0].body).toMatchObject({ p_rotation: 90, p_expected_version: 4 });
});

it('rejects a turn against current avatar/obstacle geometry before sending or changing pose', async () => {
  removeGuard();
  removeGuard = registerPlacementGuard(() => ({ ok: false, reason: 'Someone is standing there.' }));
  expect(await updateItem('item-1', { rotation: 90 })).toBe(false);
  expect(fetch).not.toHaveBeenCalled();
  expect(useItems.getState().items[0]).toEqual(sofa());
});

it.each([
  { rotation: null },
  { placement_version: undefined },
  { placement_version: -1 },
  { placement_version: 2147483648 },
  { rotation: 45 },
  { item_key: 'stool', rotation: 90 },
])('rejects corrupt modern reads/echoes: %j', async (patch) => {
  const bad = { ...sofa(), ...patch };
  mockHttp(() => jsonResponse([bad]));
  await expect(readInventoryPages(makeRoom().id)).rejects.toThrow('Invalid furniture pose');
  applyItemChange('UPDATE', bad as ReturnType<typeof sofa>);
  expect(useItems.getState().items[0]).toEqual(sofa());
});

it('rejects malformed house flags and a sticky contract downgrade instead of selecting legacy', () => {
  const room = useSession.getState().room!;
  expect(furnitureContract(makeRoom())).toBe('legacy');
  expect(furnitureContract(makeRoom({ furniture_rotation_enabled: false }))).toBe('invalid');
  expect(acceptFurnitureRoom(makeRoom(), room)).toBe(false);
  expect(
    acceptFurnitureRoom(
      makeRoom({ furniture_contract_version: 1, furniture_rotation_enabled: false }),
      room,
    ),
  ).toBe(false);
});

it('places a stored item on a house that has not been migrated yet, even though the draft says rotation 0', async () => {
  useSession.setState({ room: makeRoom() }); // no furniture columns: the old schema
  useItems.setState({
    items: [makeItem({ id: 'item-1', is_placed: false, tile_x: null, tile_y: null })],
  });
  const calls = mockHttp(() => jsonResponse(makeItem({ id: 'item-1', tile_x: 3, tile_y: 4 })));
  expect(
    await updateItem('item-1', {
      is_placed: true,
      tile_x: 3,
      tile_y: 4,
      rotation: 0,
      flipped: false,
    }),
  ).toBe(true);
  expect(calls).toHaveLength(1);
  expect(calls[0].url.pathname).toMatch(/set_item_placement$/);
  expect(calls[0].body).not.toHaveProperty('p_rotation');
  expect(useItems.getState().items[0]).toMatchObject({ is_placed: true, tile_x: 3, tile_y: 4 });
  expect(useItems.getState().items[0]).not.toHaveProperty('rotation');
});

it('still refuses a real rotation on a house that has not been migrated', async () => {
  useSession.setState({ room: makeRoom() });
  useItems.setState({ items: [makeItem({ id: 'item-1' })] });
  const calls = mockHttp(() => jsonResponse(makeItem()));
  expect(await updateItem('item-1', { rotation: 90 })).toBe(false);
  expect(calls).toHaveLength(0);
});

it('leaves out an item this app version does not know instead of failing the whole house', async () => {
  const unknown = sofa({ id: 'item-2', item_key: 'a_newer_item' });
  mockHttp(() => jsonResponse([sofa(), unknown]));
  expect(await readInventoryPages(makeRoom().id)).toEqual([sofa()]);
  // ...and a live change about it is ignored too, rather than flagging the house as unreadable.
  applyItemChange('INSERT', unknown);
  expect(useItems.getState().items.map((i) => i.id)).toEqual(['item-1']);
  expect(useItems.getState().error ?? null).toBeNull();
});

it('still fails the read when a known item is malformed', async () => {
  mockHttp(() => jsonResponse([sofa({ rotation: 45 as never })]));
  await expect(readInventoryPages(makeRoom().id)).rejects.toThrow(/Invalid furniture pose/);
});
