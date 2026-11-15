import 'fake-indexeddb/auto';
import { get, set } from 'idb-keyval';
import { beforeEach, expect, it } from 'vitest';
import {
  buildSnapshot,
  hydrate,
  loadSnapshot,
  saveSnapshot,
  type LegacySnapshot,
  type Snapshot,
} from '../src/data/offline';
import { useSession } from '../src/data/session';
import { useAreas, selectArea } from '../src/data/areas';
import { resolveAreaStyle } from '../src/data/areaThemeContract';
import {
  chooseAreaStyle,
  currentAreaStyle,
  startAreaStyleLifecycle,
  useAreaStyles,
} from '../src/data/areaStyles';
import { canMutateHouse } from '../src/data/readiness';
import { useOnline } from '../src/lib/online';
import { makeSnapshot } from './fixtures/data';
import legacy from './fixtures/legacy-snapshot-v1.json';

beforeEach(() => useOnline.setState({ online: true }));

function styledSnapshot(): Snapshot {
  const old = makeSnapshot();
  return {
    ...old,
    v: 4,
    room: { ...old.room, area_theme_contract_version: 1 },
    areaContext: {
      ...old.areaContext,
      activeAreaId: old.areaContext.areas[2].id,
      areas: old.areaContext.areas.map((area, i) => ({
        ...area,
        wall_key: i === 0 ? 'wall_wood' : 'wall_mint',
        floor_key: i === 0 ? 'floor_default' : 'floor_teal',
        theme_revision: i + 2,
      })),
    },
  };
}
const key = 'pocket-home.snapshot';

it('round-trips complete v4 styles/revisions and independently browses every room read only', async () => {
  const snap = styledSnapshot();
  hydrate(snap);
  useSession.setState({ fromSnapshot: false });
  await saveSnapshot();
  const saved = await loadSnapshot();
  expect(saved).toMatchObject({
    v: 4,
    room: snap.room,
    areaContext: snap.areaContext,
    items: snap.items,
  });
  hydrate(saved!);
  expect(useAreas.getState().activeAreaId).toBe(snap.areaContext.activeAreaId);
  for (const area of snap.areaContext.areas) {
    expect(selectArea(area.id)).toBe(true);
    expect(currentAreaStyle()).toMatchObject({
      wall_key: area.wall_key,
      floor_key: area.floor_key,
    });
    expect(canMutateHouse()).toBe(false);
    expect(chooseAreaStyle({ wall_key: 'wall_yellow' })).toBe(false);
  }
  expect(await get(key)).toEqual(saved);
});

it.each([2, 3] as const)(
  'opens historical v%i with living projection and original other-room defaults',
  async (v) => {
    const snap = { ...makeSnapshot(), v };
    snap.room.wall_key = 'wall_wood';
    snap.room.floor_key = 'floor_grey';
    await set(key, snap);
    const loaded = await loadSnapshot();
    expect(loaded).toEqual(snap);
    hydrate(loaded!);
    for (const area of snap.areaContext.areas) {
      expect(resolveAreaStyle(useSession.getState().room, area)).toEqual(
        area.template_key === 'living_room'
          ? { wall_key: 'wall_wood', floor_key: 'floor_grey' }
          : { wall_key: 'wall_default', floor_key: 'floor_default' },
      );
    }
    expect(await get(key)).toEqual(snap);
  },
);

it.each([2, 3] as const)(
  'accepts an old v%i writer receiving modern select-star fields',
  async (v) => {
    const snap = { ...styledSnapshot(), v };
    await set(key, snap);
    expect(await loadSnapshot()).toEqual(snap);
    hydrate(snap);
    expect(useAreas.getState().areas).toEqual(snap.areaContext.areas);
    expect(currentAreaStyle()).toMatchObject({ wall_key: 'wall_mint', floor_key: 'floor_teal' });
  },
);

it('accepts a v1 writer on a migrated server using its living projection without mutating the saved copy', async () => {
  const snap = {
    ...structuredClone(legacy),
    room: { ...legacy.room, area_theme_contract_version: 1, wall_key: 'wall_wood' },
  } as LegacySnapshot;
  await set(key, snap);
  const loaded = await loadSnapshot();
  hydrate(loaded!);
  expect(resolveAreaStyle(useSession.getState().room, null)).toEqual({
    wall_key: 'wall_wood',
    floor_key: snap.room.floor_key,
  });
  expect(useSession.getState().room).not.toHaveProperty('area_theme_contract_version');
  expect(canMutateHouse()).toBe(false);
  expect(loaded).toEqual(snap);
  expect(await get(key)).toEqual(snap);
});

it('retains unknown future keys and revisions through fallback rendering and a new save', async () => {
  const snap = styledSnapshot(),
    area = snap.areaContext.areas[2];
  area.wall_key = 'future-wall';
  area.floor_key = 'future-floor';
  hydrate(snap);
  expect(currentAreaStyle()).toMatchObject({ wall_key: 'future-wall', floor_key: 'future-floor' });
  useSession.setState({ fromSnapshot: false });
  await saveSnapshot();
  expect((await loadSnapshot())?.v).toBe(4);
  expect(await get(key)).toMatchObject({ areaContext: { areas: snap.areaContext.areas } });
});

it.each([
  'missing-capability',
  'null-capability',
  'future-capability',
  'missing-wall',
  'empty-floor',
  'null-revision',
  'fractional-revision',
  'negative-revision',
  'overflow-revision',
  'incomplete',
] as const)('rejects malformed v4 without replacing live stores: %s', async (defect) => {
  const good = styledSnapshot(),
    bad = styledSnapshot();
  if (defect === 'missing-capability') delete bad.room.area_theme_contract_version;
  if (defect === 'null-capability') Object.assign(bad.room, { area_theme_contract_version: null });
  if (defect === 'future-capability') Object.assign(bad.room, { area_theme_contract_version: 2 });
  if (defect === 'missing-wall') delete bad.areaContext.areas[1].wall_key;
  if (defect === 'empty-floor') bad.areaContext.areas[1].floor_key = '';
  if (defect === 'null-revision') Object.assign(bad.areaContext.areas[1], { theme_revision: null });
  if (defect === 'fractional-revision') bad.areaContext.areas[1].theme_revision = 0.5;
  if (defect === 'negative-revision') bad.areaContext.areas[1].theme_revision = -1;
  if (defect === 'overflow-revision') bad.areaContext.areas[1].theme_revision = 2147483648;
  if (defect === 'incomplete') bad.areaContext.complete = false;
  hydrate(good);
  const before = useAreas.getState();
  await set(key, bad);
  expect(await loadSnapshot()).toBeNull();
  expect(() => hydrate(bad)).toThrow();
  expect(useAreas.getState()).toBe(before);
});

it.each([2, 3] as const)(
  'does not treat incomplete modern v%i data as historical omissions',
  async (v) => {
    const snap = { ...styledSnapshot(), v };
    delete snap.areaContext.areas[1].theme_revision;
    await set(key, snap);
    expect(await loadSnapshot()).toBeNull();
  },
);

it('keeps the last good copy when a live style refresh is malformed', async () => {
  const good = styledSnapshot();
  await set(key, good);
  hydrate(good);
  useSession.setState({ fromSnapshot: false });
  useAreas.setState({
    areas: good.areaContext.areas.map((area, i) =>
      i === 1 ? { ...area, wall_key: undefined } : area,
    ),
  });
  expect(buildSnapshot()).toBeNull();
  await saveSnapshot();
  expect(await get(key)).toEqual(good);
});

it('persists only confirmed v4 styles during a draft and clears intent across offline/reconnect', async () => {
  const snap = styledSnapshot();
  hydrate(snap);
  useSession.setState({ fromSnapshot: false });
  useOnline.setState({ online: true });
  const stop = startAreaStyleLifecycle();
  try {
    expect(chooseAreaStyle({ wall_key: 'wall_yellow' })).toBe(true);
    await saveSnapshot();
    expect(await get(key)).toMatchObject({ areaContext: snap.areaContext });
    expect(JSON.stringify(await get(key))).not.toContain('baseRevision');
    useOnline.setState({ online: false });
    expect(useAreaStyles.getState().draft).toBeNull();
    hydrate((await loadSnapshot())!);
    useOnline.setState({ online: true });
    useSession.setState({ fromSnapshot: false });
    expect(useAreaStyles.getState().draft).toBeNull();
    expect(currentAreaStyle().wall_key).toBe('wall_mint');
  } finally {
    stop();
  }
});
