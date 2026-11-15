import { beforeEach, describe, expect, it, vi } from 'vitest';
import { applyItemChange, fetchItems, updateItem, useItems } from '../src/data/items';
import { mergeItemRows, restoreItemPlacement } from '../src/data/itemVersions';
import { acceptObjectRoom, objectContract, validObjectState } from '../src/data/objectContract';
import { setItemObjectState } from '../src/data/objectState';
import { useSession } from '../src/data/session';
import { supabase } from '../src/data/supabase';
import { useOnline } from '../src/lib/online';
import { useAreas } from '../src/data/areas';
import { makeItem } from './fixtures/data';
import { makeProfile, makeRoom } from './fixtures/room';
import { seedAreas } from './fixtures/areas';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';
import { OBJECT_DEFINITIONS, validObjectMedia } from '../src/game/objectDefinitions';
import { objectSeed } from '../scripts/catalog-objects';
import { CATALOG } from '../src/game/catalog';

const lamp = (patch = {}) =>
  makeItem({
    item_key: 'lamp_cream',
    rotation: 0,
    placement_version: 1,
    is_on: false,
    media_key: null,
    state_version: 0,
    ...patch,
  });

beforeEach(() => {
  useSession.setState({
    status: 'ready',
    room: makeRoom({ object_contract_version: 1 }),
    profile: makeProfile(),
    fromSnapshot: false,
  });
  seedAreas();
  useOnline.setState({ online: true });
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: null }, error: null });
});

describe('object contract and definitions', () => {
  it('rejects unknown and prototype keys without throwing', () => {
    expect(validObjectMedia('__proto__', 'calm')).toBe(false);
    expect(validObjectMedia('constructor', 'scenery')).toBe(false);
  });
  it('distinguishes absent legacy from malformed modern contracts and prevents downgrade', () => {
    expect(objectContract(makeRoom())).toBe('legacy');
    const modern = makeRoom({ object_contract_version: 1 });
    expect(acceptObjectRoom(makeRoom(), modern)).toBe(false);
    expect(objectContract({ ...modern, object_contract_version: 2 } as never)).toBe('invalid');
  });
  it.each([
    { state_version: -1 },
    { state_version: 2147483648 },
    { state_version: undefined },
    { media_key: undefined },
    { media_key: 'calm' },
    { is_on: 'true' },
    { is_on: true, is_placed: false },
    { item_key: 'stool', is_on: true },
  ])('rejects malformed/inappropriate object state %j', (patch) => {
    expect(validObjectState(lamp(patch), true)).toBe(false);
  });
  it('validates TV/player options and publishes only the approved object purchases', () => {
    expect(validObjectState(lamp({ item_key: 'tv', media_key: 'scenery' }), true)).toBe(true);
    expect(validObjectState(lamp({ item_key: 'tv', media_key: 'calm' }), true)).toBe(false);
    expect(validObjectState(makeItem(), false)).toBe(true);
    for (const key of ['tv', 'record_player', 'piano'])
      expect(CATALOG.find((item) => item.key === key)?.purchasable).toBe(true);
    expect(Object.keys(OBJECT_DEFINITIONS)).toHaveLength(10);
    expect(objectSeed(CATALOG)).toContain('information_schema.columns');
    expect(objectSeed(CATALOG)).toContain('lamp_cream');
  });
});

describe('independent revision groups', () => {
  it('accepts power with equal placement revision and preserves a newer move', () => {
    const moved = lamp({ tile_x: 10, placement_version: 4 });
    const switched = lamp({ is_on: true, state_version: 2, placement_version: 2 });
    expect(mergeItemRows(moved, switched)).toMatchObject({
      tile_x: 10,
      placement_version: 4,
      is_on: true,
      state_version: 2,
    });
    useItems.setState({ items: [lamp()] });
    applyItemChange('UPDATE', lamp({ is_on: true, state_version: 1 }));
    expect(useItems.getState().items[0].is_on).toBe(true);
  });
  it('does not lose newer power to a delayed placement response', () => {
    expect(
      mergeItemRows(
        lamp({ is_on: true, state_version: 5 }),
        lamp({ placement_version: 3, tile_x: 8 }),
      ),
    ).toMatchObject({ tile_x: 8, placement_version: 3, is_on: true, state_version: 5 });
  });
  it('rejects identity substitution and keeps state when legacy data arrives', () => {
    expect(() => mergeItemRows(lamp(), lamp({ room_id: 'other' }))).toThrow('identity');
    const legacy = makeItem({ item_key: 'lamp_cream' });
    expect(mergeItemRows(lamp({ is_on: true, state_version: 2 }), legacy)).toMatchObject({
      is_on: true,
      state_version: 2,
    });
    useItems.setState({ items: [lamp()] });
    applyItemChange('UPDATE', { ...lamp(), state_version: undefined });
    expect(useItems.getState().error).toMatch(/could not be read/);
  });
  it('rolls back its placement after a power merge without reverting power', () => {
    const before = lamp(),
      optimistic = lamp({ tile_x: 8 });
    const confirmed = mergeItemRows(optimistic, lamp({ is_on: true, state_version: 1 }));
    expect(restoreItemPlacement(confirmed, optimistic, before)).toMatchObject({
      tile_x: before.tile_x,
      is_on: true,
      state_version: 1,
    });
    const partner = lamp({ placement_version: 2, tile_x: 9 });
    expect(restoreItemPlacement(partner, optimistic, before)).toBe(partner);
  });
  it('inventory refresh merges newer power and newer placement independently', async () => {
    useItems.setState({ items: [lamp({ placement_version: 4, tile_x: 10 })] });
    mockHttp(() => jsonResponse([lamp({ is_on: true, state_version: 2 })]));
    await fetchItems(makeRoom().id);
    expect(useItems.getState().items[0]).toMatchObject({
      placement_version: 4,
      tile_x: 10,
      is_on: true,
      state_version: 2,
    });
  });
  it('a failed optimistic move keeps a simultaneous confirmed power change', async () => {
    useItems.setState({ items: [lamp()] });
    const response = deferred<Response>();
    mockHttp(({ url }) =>
      url.pathname.includes('/rpc/')
        ? response.promise
        : jsonResponse([lamp({ is_on: true, state_version: 1 })]),
    );
    const request = updateItem(lamp().id, { tile_x: 8 });
    applyItemChange('UPDATE', lamp({ is_on: true, state_version: 1 }));
    response.resolve(apiError());
    expect(await request).toBe(false);
    expect(useItems.getState().items[0]).toMatchObject({
      tile_x: lamp().tile_x,
      is_on: true,
      state_version: 1,
    });
  });
});

describe('guarded explicit writes', () => {
  it('does not resurrect an item sold in the same account while its response was delayed', async () => {
    useItems.setState({ items: [lamp()] });
    const response = deferred<Response>();
    mockHttp(({ url }) => (url.pathname.includes('/rpc/') ? response.promise : jsonResponse([])));
    const request = setItemObjectState(lamp().id, { is_on: true, media_key: null });
    applyItemChange('DELETE', { id: lamp().id });
    response.resolve(jsonResponse(lamp({ is_on: true, state_version: 1 })));
    expect(await request).toBe(false);
    expect(useItems.getState().items).toEqual([]);
  });
  it('rejects a success payload that changed state without advancing its revision', async () => {
    useItems.setState({ items: [lamp()] });
    mockHttp(({ url }) =>
      url.pathname.includes('/rpc/')
        ? jsonResponse(lamp({ is_on: true, state_version: 0 }))
        : jsonResponse([lamp()]),
    );
    expect(await setItemObjectState(lamp().id, { is_on: true, media_key: null })).toBe(false);
    expect(useItems.getState().items[0].is_on).toBe(false);
  });
  it('sends desired state and both revisions, without an optimistic change', async () => {
    useItems.setState({ items: [lamp()] });
    const response = deferred<Response>();
    const calls = mockHttp(() => response.promise);
    const request = setItemObjectState(lamp().id, { is_on: true, media_key: null });
    expect(useItems.getState().items[0].is_on).toBe(false);
    expect(await setItemObjectState(lamp().id, { is_on: true, media_key: null })).toBe(false);
    await vi.waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].body).toMatchObject({
      p_is_on: true,
      p_expected_state_version: 0,
      p_expected_placement_version: 1,
    });
    response.resolve(jsonResponse(lamp({ is_on: true, state_version: 1 })));
    expect(await request).toBe(true);
    expect(calls).toHaveLength(1);
    expect(useItems.getState()).toMatchObject({
      pending: {},
      items: [expect.objectContaining({ is_on: true })],
    });
  });
  it.each(['offline', 'snapshot', 'legacy', 'stored', 'other area'])(
    'refuses %s before HTTP',
    async (mode) => {
      useItems.setState({
        items: [
          lamp(
            mode === 'stored'
              ? { is_placed: false, area_id: null }
              : mode === 'other area'
                ? { area_id: 'another' }
                : {},
          ),
        ],
      });
      if (mode === 'offline') useOnline.setState({ online: false });
      if (mode === 'snapshot') useSession.setState({ fromSnapshot: true });
      if (mode === 'legacy') useSession.setState({ room: makeRoom() });
      expect(await setItemObjectState(lamp().id, { is_on: true, media_key: null })).toBe(false);
      expect(fetch).not.toHaveBeenCalled();
    },
  );
  it('reconciles a lost response once without retrying the mutation', async () => {
    useItems.setState({ items: [lamp()] });
    const calls = mockHttp(({ url }) =>
      url.pathname.includes('/rpc/')
        ? apiError('item_state_conflict')
        : jsonResponse([lamp({ is_on: true, state_version: 2 })]),
    );
    expect(await setItemObjectState(lamp().id, { is_on: true, media_key: null })).toBe(false);
    expect(calls.filter((x) => x.url.pathname.includes('/rpc/'))).toHaveLength(1);
    expect(useItems.getState()).toMatchObject({
      unconfirmed: {},
      items: [expect.objectContaining({ state_version: 2 })],
    });
  });
  it('ignores old-account replies and does not resurrect a removed item', async () => {
    useItems.setState({ items: [lamp()] });
    const response = deferred<Response>();
    mockHttp(() => response.promise);
    const request = setItemObjectState(lamp().id, { is_on: true, media_key: null });
    useSession.setState({ profile: makeProfile({ id: 'another-user' }) });
    useItems.setState({ items: [] });
    response.resolve(jsonResponse(lamp({ is_on: true, state_version: 1 })));
    expect(await request).toBe(false);
    expect(useItems.getState().items).toEqual([]);
  });
  it('a room change cannot apply a late success to the new view', async () => {
    useItems.setState({ items: [lamp()] });
    const response = deferred<Response>();
    mockHttp(({ url }) =>
      url.pathname.includes('/rpc/')
        ? response.promise
        : jsonResponse([lamp({ is_on: true, state_version: 1 })]),
    );
    const request = setItemObjectState(lamp().id, { is_on: true, media_key: null });
    useAreas.setState({ viewEpoch: 'next-view' });
    response.resolve(jsonResponse(lamp({ is_on: true, state_version: 1 })));
    expect(await request).toBe(false); // Confirmed data may refresh, but no action/audio success.
    expect(useItems.getState().pending).toEqual({});
  });
});
