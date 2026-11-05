import { get, set } from 'idb-keyval';
import 'fake-indexeddb/auto';
import { expect, it } from 'vitest';
import { hydrate, loadSnapshot, saveSnapshot } from '../src/data/offline';
import { useItems } from '../src/data/items';
import { useOnline } from '../src/lib/online';
import { useSession } from '../src/data/session';
import { canMutateHouse } from '../src/data/readiness';
import { makeSnapshot, makeItem } from './fixtures/data';

it('round-trips all four pose fields in v3, retaining flags and keeping the cached home read only', async () => {
  const snap = makeSnapshot();
  snap.room.furniture_contract_version = 2;
  snap.room.furniture_rotation_enabled = true;
  snap.items = [
    makeItem({ item_key: 'sofa_cozy_rose', rotation: 270, flipped: true, placement_version: 19 }),
  ];
  useOnline.setState({ online: true });
  hydrate(snap);
  useSession.setState({ fromSnapshot: false });
  await saveSnapshot();
  const saved = await loadSnapshot();
  expect(saved).toMatchObject({ v: 3, room: snap.room, items: snap.items });
  hydrate(saved!);
  expect(canMutateHouse()).toBe(false);
  expect(useItems.getState().items).toEqual(snap.items);
});

it('normalizes a known v2 copy with absent pose fields without rewriting the stored legacy copy', async () => {
  const snap = { ...makeSnapshot(), v: 2 as const, items: [makeItem()] };
  await set('pocket-home.snapshot', snap);
  const loaded = await loadSnapshot();
  expect(loaded).toEqual(snap);
  hydrate(loaded!);
  expect(useItems.getState().items[0]).toMatchObject({ rotation: 0, placement_version: 0 });
  expect(await get('pocket-home.snapshot')).toEqual(snap);
});

it.each([
  { rotation: null },
  { placement_version: undefined },
  { placement_version: -1 },
  { rotation: 45 },
  { item_key: 'stool', rotation: 90 },
])('refuses malformed modern cached poses without coercion: %j', async (patch) => {
  const snap = makeSnapshot();
  Object.assign(snap.items[0], patch);
  await set('pocket-home.snapshot', snap);
  expect(await loadSnapshot()).toBeNull();
  expect(() => hydrate(snap)).toThrow('Invalid saved furniture');
});
