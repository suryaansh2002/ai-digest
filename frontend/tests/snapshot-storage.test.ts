import 'fake-indexeddb/auto';
import { clear, get, set } from 'idb-keyval';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  buildSnapshot,
  clearSnapshot,
  hydrate,
  loadSnapshot,
  saveSnapshot,
  type LegacySnapshot,
} from '../src/data/offline';
import { useSession } from '../src/data/session';
import { useItems } from '../src/data/items';
import { usePets } from '../src/data/pets';
import { useQuests } from '../src/data/quests';
import { useAreas } from '../src/data/areas';
import { makeSnapshot } from './fixtures/data';
import legacySnapshot from './fixtures/legacy-snapshot-v1.json';

beforeEach(async () => {
  await clear();
});
afterEach(async () => {
  await clear();
});

describe('saved room persistence', () => {
  it('restores a v2 room selection with its complete policy but keeps mutations read only', async () => {
    const snap = makeSnapshot();
    snap.areaContext.activeAreaId = snap.areaContext.areas[2].id;
    await set('pocket-home.snapshot', snap);
    const loaded = await loadSnapshot();
    expect(loaded).toEqual(snap);
    hydrate(loaded!);
    expect(useAreas.getState()).toMatchObject({
      activeAreaId: snap.areaContext.activeAreaId,
      complete: true,
      areas: snap.areaContext.areas,
    });
    expect(useSession.getState().fromSnapshot).toBe(true);
  });
  it.each(['missing-starter', 'foreign-placement', 'missing-policy'] as const)(
    'rejects a corrupt v2 cache: %s',
    async (defect) => {
      const snap = makeSnapshot();
      if (defect === 'missing-starter') snap.areaContext.areas.pop();
      if (defect === 'foreign-placement') snap.items[0].area_id = 'foreign';
      if (defect === 'missing-policy') snap.areaContext.rules = [];
      await set('pocket-home.snapshot', snap);
      expect(await loadSnapshot()).toBeNull();
    },
  );
  it('restores a fixed pre-area saved home without losing its layout or household data', async () => {
    // Keep this JSON independent of factories that will evolve with the new schema.
    const legacy = structuredClone(legacySnapshot) as LegacySnapshot;
    await set('pocket-home.snapshot', legacy);
    const loaded = await loadSnapshot();
    expect(loaded).toEqual(legacy);
    hydrate(loaded!);
    expect(useSession.getState()).toMatchObject({
      fromSnapshot: true,
      room: legacy.room,
      members: legacy.members,
    });
    expect(useItems.getState().items).toEqual(
      legacy.items.map((item) => ({ ...item, area_id: null, rotation: 0, placement_version: 0 })),
    );
    expect(usePets.getState()).toMatchObject({ pets: legacy.pets, eggs: legacy.eggs });
    expect(useQuests.getState()).toMatchObject({
      posts: legacy.posts,
      reactions: legacy.reactions,
    });
    expect(await get('pocket-home.snapshot')).toEqual(legacy);
  });

  it('saves the current room and related stores through IndexedDB', async () => {
    const snap = makeSnapshot();
    const savedAt = Date.parse('2026-10-31T00:10:00Z');
    vi.spyOn(Date, 'now').mockReturnValue(savedAt);
    hydrate(snap);
    useSession.setState({ fromSnapshot: false });
    await saveSnapshot();
    const loaded = await loadSnapshot();
    expect(loaded).toMatchObject({
      v: 3,
      savedAt,
      profile: snap.profile,
      room: snap.room,
      items: snap.items,
      pets: snap.pets,
      eggs: snap.eggs,
      posts: snap.posts,
    });
    expect(loaded).not.toBe(snap);
  });

  it('does not replace a saved copy while signed out', async () => {
    const snap = makeSnapshot();
    await set('pocket-home.snapshot', snap);
    expect(buildSnapshot()).toBeNull();
    await saveSnapshot();
    expect(await loadSnapshot()).toEqual(snap);
  });

  it.each([undefined, { v: 2 }, null])(
    'ignores absent and unsupported snapshot versions (%j)',
    async (value) => {
      await set('pocket-home.snapshot', value);
      expect(await loadSnapshot()).toBeNull();
    },
  );

  it('hydrates every data store and marks it as loaded', () => {
    const snap = makeSnapshot();
    hydrate(snap);
    expect(useItems.getState()).toMatchObject({ items: snap.items, loaded: true });
    expect(usePets.getState()).toMatchObject({ pets: snap.pets, eggs: snap.eggs, loaded: true });
    expect(useQuests.getState()).toMatchObject({
      posts: snap.posts,
      reactions: snap.reactions,
      loaded: true,
    });
    expect(useSession.getState()).toMatchObject({
      status: 'ready',
      fromSnapshot: true,
      authMessage: null,
    });
  });

  it('removes a stored snapshot', async () => {
    await set('pocket-home.snapshot', makeSnapshot());
    await clearSnapshot();
    expect(await get('pocket-home.snapshot')).toBeUndefined();
    expect(await loadSnapshot()).toBeNull();
  });

  it('handles unavailable storage on reads and writes', async () => {
    hydrate(makeSnapshot());
    vi.spyOn(IDBObjectStore.prototype, 'get').mockImplementation(() => {
      throw new Error('blocked storage');
    });
    expect(await loadSnapshot()).toBeNull();
    vi.spyOn(IDBObjectStore.prototype, 'put').mockImplementation(() => {
      throw new Error('quota exceeded');
    });
    await expect(saveSnapshot()).resolves.toBeUndefined();
    await expect(clearSnapshot()).resolves.toBeUndefined();
  });
});
