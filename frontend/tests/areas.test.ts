import { beforeEach, describe, expect, it, vi } from 'vitest';
import { clearAreas, loadAreas, readAreaPages, selectArea, useAreas } from '../src/data/areas';
import { canMutateHouse } from '../src/data/readiness';
import { useSession } from '../src/data/session';
import { useOnline } from '../src/lib/online';
import { areaItems } from '../src/game/areaItems';
import { useEdit } from '../src/features/decorate/editStore';
import { hydrate, buildSnapshot, type LegacySnapshot } from '../src/data/offline';
import legacy from './fixtures/legacy-snapshot-v1.json';
import { areaFixture, areaResponse, makeArea, seedAreas, livingId } from './fixtures/areas';
import { makeItem } from './fixtures/data';
import { makeProfile, makeRoom } from './fixtures/room';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';
import { memoryStorage } from './support/storage';
import { seedModernStyles } from './fixtures/styles';

beforeEach(() => {
  vi.stubGlobal('localStorage', memoryStorage());
  useOnline.setState({ online: true });
  useSession.setState({
    status: 'ready',
    room: makeRoom(),
    profile: makeProfile(),
    fromSnapshot: false,
  });
});

describe('complete, owned room context', () => {
  it('keeps newer confirmed styles and the latest selection when an older full read finishes', async () => {
    seedAreas();
    const fixture = seedModernStyles(),
      response = deferred<Response>();
    mockHttp(({ url }) =>
      url.pathname.endsWith('/areas') ? response.promise : areaResponse(url)!,
    );
    const pending = loadAreas(fixture.room, makeProfile().id);
    selectArea(fixture.areas[2].id);
    const epoch = useAreas.getState().viewEpoch;
    useAreas.setState({
      areas: fixture.areas.map((a, i) =>
        i === 1 ? { ...a, wall_key: 'wall_wood', theme_revision: 8 } : a,
      ),
    });
    response.resolve(
      jsonResponse(
        fixture.areas.map((a, i) =>
          i === 1 ? { ...a, name: 'Renamed kitchen', wall_key: 'wall_mint', theme_revision: 3 } : a,
        ),
      ),
    );
    expect(await pending).toBe(true);
    expect(useAreas.getState()).toMatchObject({
      activeAreaId: fixture.areas[2].id,
      viewEpoch: epoch,
    });
    expect(useAreas.getState().areas[1]).toMatchObject({
      name: 'Renamed kitchen',
      wall_key: 'wall_wood',
      theme_revision: 8,
    });
  });
  it('rejects a partial modern response without replacing confirmed rows', async () => {
    seedAreas();
    const fixture = seedModernStyles();
    const partial = fixture.areas.map((a, i) =>
      i === 1 ? { ...a, theme_revision: undefined } : a,
    );
    mockHttp(({ url }) =>
      url.pathname.endsWith('/areas') ? jsonResponse(partial) : areaResponse(url)!,
    );
    expect(await loadAreas(fixture.room, makeProfile().id)).toBe(false);
    expect(useAreas.getState().areas).toEqual(fixture.areas);
    expect(useAreas.getState().complete).toBe(false);
    expect(canMutateHouse()).toBe(false);
  });
  it('loads policy, templates and all rooms before allowing writes', async () => {
    mockHttp(({ url }) => areaResponse(url) ?? apiError());
    expect(canMutateHouse()).toBe(false);
    expect(await loadAreas(makeRoom(), makeProfile().id)).toBe(true);
    expect(canMutateHouse()).toBe(true);
    expect(useAreas.getState()).toMatchObject({
      complete: true,
      activeAreaId: livingId,
      livingAreaId: livingId,
    });
  });
  it('uses a compound cursor across tied timestamps and returns every page', async () => {
    const all = areaFixture().areas;
    let page = 0;
    const calls = mockHttp(() => jsonResponse([all.slice(0, 2), all.slice(2, 4), []][page++]));
    expect(await readAreaPages(makeRoom().id, 2)).toEqual(all);
    expect(calls[1].url.searchParams.get('or')).toContain(all[1].id);
    expect(calls[2].url.searchParams.get('or')).toContain(all[3].id);
  });
  it('rejects repeated pages instead of looping', async () => {
    mockHttp(() => jsonResponse(areaFixture().areas.slice(0, 2)));
    await expect(readAreaPages(makeRoom().id, 2)).rejects.toThrow('did not advance');
  });
  it('does not manufacture a default room when metadata is incomplete', async () => {
    mockHttp(({ url }) =>
      url.pathname.endsWith('/areas')
        ? jsonResponse(areaFixture().areas.filter((a) => a.id !== livingId))
        : areaResponse(url)!,
    );
    expect(await loadAreas(makeRoom(), makeProfile().id)).toBe(false);
    expect(useAreas.getState()).toMatchObject({
      status: 'error',
      complete: false,
      activeAreaId: null,
    });
    expect(canMutateHouse()).toBe(false);
  });
  it('ignores a delayed response after the account context is cleared', async () => {
    const response = deferred<Response>();
    mockHttp(({ url }) =>
      url.pathname.endsWith('/areas') ? response.promise : areaResponse(url)!,
    );
    const pending = loadAreas(makeRoom(), makeProfile().id);
    clearAreas();
    response.resolve(jsonResponse(areaFixture().areas));
    expect(await pending).toBe(false);
    expect(useAreas.getState().areas).toEqual([]);
  });
  it('shares an in-flight load with concurrent session and realtime refreshes', async () => {
    const response = deferred<Response>();
    const calls = mockHttp(({ url }) =>
      url.pathname.endsWith('/areas') ? response.promise : areaResponse(url)!,
    );
    const one = loadAreas(makeRoom(), makeProfile().id),
      two = loadAreas(makeRoom(), makeProfile().id);
    response.resolve(jsonResponse(areaFixture().areas));
    expect(await Promise.all([one, two])).toEqual([true, true]);
    expect(calls.filter((c) => c.url.pathname.endsWith('/areas'))).toHaveLength(1);
  });
  it('remembers the local selection and clears editing on a room change', () => {
    seedAreas();
    const bedroom = areaFixture().areas.find((a) => a.template_key === 'bedroom')!;
    useEdit.setState({
      editing: true,
      selectedId: 'item-1',
      ghost: { x: 2, y: 4, ok: true, reason: null },
    });
    expect(selectArea(bedroom.id)).toBe(true);
    expect(useEdit.getState()).toMatchObject({ editing: false, selectedId: null, ghost: null });
    expect(selectArea('foreign')).toBe(false);
    expect(useAreas.getState().activeAreaId).toBe(bedroom.id);
  });
  it('preserves a local room change made during a metadata refresh', async () => {
    seedAreas();
    const response = deferred<Response>();
    mockHttp(({ url }) =>
      url.pathname.endsWith('/areas') ? response.promise : areaResponse(url)!,
    );
    const pending = loadAreas(makeRoom(), makeProfile().id);
    const bedroom = areaFixture().areas[2].id;
    selectArea(bedroom);
    const epoch = useAreas.getState().viewEpoch;
    response.resolve(jsonResponse(areaFixture().areas));
    expect(await pending).toBe(true);
    expect(useAreas.getState()).toMatchObject({ activeAreaId: bedroom, viewEpoch: epoch });
  });
  it('keeps non-living selection gated while rollout is disabled', async () => {
    mockHttp(({ url }) => areaResponse(url)!);
    await loadAreas(makeRoom({ area_expansion_enabled: false }), makeProfile().id);
    expect(selectArea(areaFixture().areas[1].id)).toBe(false);
  });
  it('does not mistake a foreign room for an owned one', async () => {
    mockHttp(({ url }) =>
      url.pathname.endsWith('/areas')
        ? jsonResponse([makeArea({ room_id: 'foreign' })])
        : areaResponse(url)!,
    );
    expect(await loadAreas(makeRoom(), makeProfile().id)).toBe(false);
  });
});

it('uses the same placement selection for visible furniture and collision inputs', () => {
  const own = makeItem(),
    other = makeItem({ id: 'other', area_id: 'bedroom' }),
    stored = makeItem({ id: 'stored', is_placed: false });
  expect(areaItems([own, other, stored], livingId)).toEqual([own]);
  expect(areaItems([own, other, stored], null)).toEqual([]);
  expect(areaItems([own, other, stored], null, true)).toEqual([own, other]);
});

it('keeps a v1 view read-only through reconnect until a live session commits', async () => {
  hydrate(structuredClone(legacy) as LegacySnapshot);
  expect(useAreas.getState().status).toBe('legacy');
  expect(useAreas.getState().activeAreaId).toBeNull();
  expect(canMutateHouse()).toBe(false);
  expect(buildSnapshot()).toBeNull();
  mockHttp(({ url }) => areaResponse(url)!);
  await loadAreas(makeRoom(), makeProfile().id);
  expect(canMutateHouse()).toBe(false);
  useSession.setState({ room: makeRoom(), fromSnapshot: false });
  expect(canMutateHouse()).toBe(true);
});

describe('a database that has not been migrated yet', () => {
  // The old schema's room row has no house columns at all.
  const unmigrated = () => {
    const room: Partial<ReturnType<typeof makeRoom>> = makeRoom();
    delete room.house_type_key;
    delete room.house_type_version;
    delete room.area_expansion_enabled;
    return room as ReturnType<typeof makeRoom>;
  };

  it('shows the house read-only instead of failing to load', async () => {
    const calls = mockHttp(() => apiError());
    expect(await loadAreas(unmigrated(), makeProfile().id)).toBe(true);
    expect(useAreas.getState()).toMatchObject({
      status: 'legacy',
      complete: false,
      activeAreaId: null,
      error: null,
      expansionEnabled: false,
    });
    expect(calls).toHaveLength(0); // the new tables do not exist yet: nothing to ask
    expect(canMutateHouse()).toBe(false);
    expect(buildSnapshot()).toBeNull(); // and no half-known house is saved for offline
  });

  it('shows every placed item, as the old client did', async () => {
    await loadAreas(unmigrated(), makeProfile().id);
    const legacyView = useAreas.getState().status === 'legacy';
    const items = [makeItem(), makeItem({ id: 'b', is_placed: false })];
    expect(areaItems(items, useAreas.getState().activeAreaId, legacyView)).toEqual([items[0]]);
  });

  it('still reports a half-migrated room as an error rather than hiding it', async () => {
    mockHttp(() => apiError());
    const half = { ...makeRoom(), house_type_key: '', house_type_version: 0 };
    expect(await loadAreas(half, makeProfile().id)).toBe(false);
    expect(useAreas.getState().status).toBe('error');
  });

  it('loads normally once the database has been updated', async () => {
    await loadAreas(unmigrated(), makeProfile().id);
    mockHttp(({ url }) => areaResponse(url) ?? apiError());
    expect(await loadAreas(makeRoom(), makeProfile().id)).toBe(true);
    expect(useAreas.getState().status).toBe('ready');
    expect(canMutateHouse()).toBe(true);
  });
});
