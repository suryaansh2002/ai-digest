import 'fake-indexeddb/auto';
import { get, set } from 'idb-keyval';
import { beforeEach, expect, it } from 'vitest';
import {
  buildSnapshot,
  hydrate,
  loadSnapshot,
  saveSnapshot,
  type ObjectSnapshot,
} from '../src/data/offline';
import { useSession } from '../src/data/session';
import { useItems } from '../src/data/items';
import { useOnline } from '../src/lib/online';
import { makeItem, makeSnapshot } from './fixtures/data';
import { objectContract } from '../src/data/objectContract';

const KEY = 'pocket-home.snapshot';
function snapshot(): ObjectSnapshot {
  const old = makeSnapshot();
  return {
    ...old,
    v: 5,
    room: {
      ...old.room,
      furniture_contract_version: 1,
      furniture_rotation_enabled: false,
      area_theme_contract_version: 1,
      object_contract_version: 1,
    },
    items: [
      makeItem({
        item_key: 'lamp_cream',
        rotation: 0,
        placement_version: 2,
        is_on: true,
        media_key: null,
        state_version: 3,
      }),
    ],
    areaContext: {
      ...old.areaContext,
      complete: true,
      areas: old.areaContext.areas.map((area) => ({
        ...area,
        wall_key: 'wall_default',
        floor_key: 'floor_default',
        theme_revision: 0,
      })),
    },
  };
}
beforeEach(async () => {
  await set(KEY, undefined);
  useOnline.setState({ online: true });
});

it('round-trips only confirmed v5 state without inventing a listening preference', async () => {
  hydrate(snapshot());
  useSession.setState({ fromSnapshot: false });
  const saved = buildSnapshot();
  expect(saved).toMatchObject({
    v: 5,
    items: [expect.objectContaining({ is_on: true, state_version: 3 })],
  });
  await saveSnapshot();
  const loaded = await loadSnapshot();
  hydrate(loaded!);
  expect(useItems.getState().items).toEqual(snapshot().items);
  expect(useSession.getState().fromSnapshot).toBe(true);
  expect(JSON.stringify(saved)).not.toMatch(/listening|audioHandle/);
});

it.each(['pending', 'unconfirmed', 'partial', 'invalid revision', 'invalid contract'])(
  'does not overwrite a good snapshot with %s data',
  async (mode) => {
    const good = snapshot();
    await set(KEY, good);
    hydrate(good);
    useSession.setState({ fromSnapshot: false });
    if (mode === 'pending') useItems.setState({ pending: { id: 'scope' } });
    if (mode === 'unconfirmed') useItems.setState({ unconfirmed: { id: 'scope' } });
    if (mode === 'partial')
      useItems.setState({ items: [makeItem({ rotation: 0, placement_version: 0 })] });
    if (mode === 'invalid revision')
      useItems.setState({ items: [{ ...good.items[0], state_version: -1 }] });
    if (mode === 'invalid contract')
      useSession.setState({ room: { ...good.room, object_contract_version: 2 } as never });
    expect(buildSnapshot()).toBeNull();
    await saveSnapshot();
    expect(await get(KEY)).toEqual(good);
  },
);

it.each([2, 3, 4] as const)(
  'loads old v%i as unknown object state without changing the stored copy',
  async (v) => {
    const old = { ...snapshot(), v };
    await set(KEY, old);
    hydrate((await loadSnapshot())!);
    expect(objectContract(useSession.getState().room)).toBe('legacy');
    expect(useItems.getState().items[0]).not.toHaveProperty('is_on');
    expect(useItems.getState().items[0]).not.toHaveProperty('state_version');
    expect(await get(KEY)).toEqual(old);
  },
);

it('rejects a v5 copy missing the explicit capability or one of its item fields', async () => {
  const missingPose = snapshot();
  delete missingPose.room.furniture_contract_version;
  delete missingPose.room.furniture_rotation_enabled;
  await set(KEY, missingPose);
  expect(await loadSnapshot()).toBeNull();
  const missingRoom = snapshot();
  delete missingRoom.room.object_contract_version;
  await set(KEY, missingRoom);
  expect(await loadSnapshot()).toBeNull();
  const partial = snapshot();
  delete partial.items[0].media_key;
  await set(KEY, partial);
  expect(await loadSnapshot()).toBeNull();
});

it('retains all three actual media objects and choices in a confirmed v5 copy', async () => {
  const saved = snapshot();
  saved.items = ['tv', 'record_player', 'piano'].map((key, index) => ({
    ...saved.items[0],
    id: `00000000-0000-4000-8000-00000000001${index}`,
    item_key: key,
    is_on: key !== 'piano',
    media_key: key === 'tv' ? 'programme' : key === 'record_player' ? 'evening' : null,
  }));
  await set(KEY, saved);
  hydrate((await loadSnapshot())!);
  expect(useItems.getState().items.map((x) => [x.item_key, x.is_on, x.media_key])).toEqual([
    ['tv', true, 'programme'],
    ['record_player', true, 'evening'],
    ['piano', false, null],
  ]);
  expect(JSON.stringify(await get(KEY))).not.toMatch(/listening|audioScope|audioHandle/);
});

it('cannot load a modern player with a TV channel as its selected track', async () => {
  const bad = snapshot();
  bad.items[0] = { ...bad.items[0], item_key: 'record_player', media_key: 'scenery' };
  await set(KEY, bad);
  expect(await loadSnapshot()).toBeNull();
});

it('keeps a legacy media copy unchanged and exposes unknown power rather than inventing OFF', async () => {
  const old = { ...snapshot(), v: 4 as const };
  old.items[0] = { ...old.items[0], item_key: 'record_player', media_key: 'evening' };
  await set(KEY, old);
  hydrate((await loadSnapshot())!);
  expect(useItems.getState().items[0]).not.toHaveProperty('is_on');
  expect(useItems.getState().items[0]).not.toHaveProperty('media_key');
  expect(await get(KEY)).toEqual(old);
});
