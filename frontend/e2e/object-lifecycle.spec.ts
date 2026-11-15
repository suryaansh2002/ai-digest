import { test, expect, ready, itemsOf } from './helpers';
import type { Page } from '@playwright/test';
import {
  arrangeObjectHome,
  objectScene,
  objectAudioProof,
  openObjects,
  closeObjects,
  listenObject,
  recordPlayerIsOn,
} from './object-helpers';
import { captureObjectReview } from './object-review-capture';
import { openSavedOffline, readSavedSnapshot } from './offline-helpers';
import type { Item } from '../src/data/items';
import type { ObjectSnapshot } from '../src/data/offline';
import { mkdir, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';

test.use({ debugOverlay: false, hasTouch: true, arrivalNotifications: false });
const diagnostics = (page: Page) =>
  page.evaluate(() => ({
    audio: window.__pocket.diagnostics.audio(),
    bus: window.__pocket.diagnostics.bus(),
    canvas: document.querySelectorAll('canvas').length,
  }));
async function enter(page: Page, name: string) {
  await page.getByRole('button', { name: 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: new RegExp(`^Enter ${name} \\(`) }).click();
}
async function power(page: Page, item: Item, on: boolean, media = item.media_key!) {
  return page.evaluate(
    async ({ item, on, media }) => {
      const { data, error } = await window.__pocket.supabase.rpc('set_item_state', {
        p_room: item.room_id,
        p_item: item.id,
        p_is_on: on,
        p_media_key: media,
        p_expected_state_version: item.state_version,
        p_expected_placement_version: item.placement_version,
      });
      return { data, error: error?.message ?? null };
    },
    { item, on, media },
  );
}
async function place(
  page: Page,
  item: Item,
  patch: { area?: string; x?: number; y?: number; stored?: boolean },
) {
  return page.evaluate(
    async ({ item, patch }) => {
      const { data, error } = await window.__pocket.supabase.rpc('set_item_placement_v2', {
        p_room: item.room_id,
        p_item: item.id,
        p_area: patch.stored ? null : (patch.area ?? item.area_id),
        p_is_placed: !patch.stored,
        p_tile_x: patch.stored ? null : (patch.x ?? item.tile_x),
        p_tile_y: patch.stored ? null : (patch.y ?? item.tile_y),
        p_flipped: item.flipped,
        p_rotation: item.rotation,
        p_expected_version: item.placement_version,
      });
      if (error) throw error;
      return data;
    },
    { item, patch },
  );
}
const itemOf = async (page: Page, key: string) =>
  (await itemsOf(page)).find((x) => x.item_key === key)!;
async function settled(page: Page) {
  await expect.poll(async () => (await diagnostics(page)).audio.pending).toBe(0);
  await expect.poll(async () => (await diagnostics(page)).audio.voices).toBe(0);
}

test.describe('live interruption and resource checks', () => {
  test.beforeEach(async ({ home }) => arrangeObjectHome(home));

  test('competing selections and a delayed power reply preserve a newer move; transfer/store/sell clean up', async ({
    home,
  }, info) => {
    const a = home.a.page,
      b = home.b.page,
      tv = await itemOf(a, 'tv');
    const raced = await Promise.all([
      power(a, tv, true, 'aquarium'),
      power(b, tv, false, 'scenery'),
    ]);
    expect(raced.filter((x) => x.error === null)).toHaveLength(1);
    expect(raced.some((x) => x.error?.includes('conflict'))).toBe(true);
    await expect.poll(async () => (await itemOf(a, 'tv')).state_version).toBe(1);
    await expect.poll(async () => (await itemOf(b, 'tv')).state_version).toBe(1);
    let release = () => {},
      committed = () => {},
      finished = () => {};
    const gate = new Promise<void>((r) => (release = r)),
      commit = new Promise<void>((r) => (committed = r)),
      done = new Promise<void>((r) => (finished = r));
    await a.route('**/rest/v1/rpc/set_item_state', async (route) => {
      const response = await route.fetch();
      committed();
      await gate;
      await route.fulfill({ response });
      finished();
    });
    await openObjects(a);
    await a.getByRole('button', { name: /^Turn (on|off) Walnut TV$/ }).click();
    await commit;
    await expect.poll(async () => (await itemOf(b, 'tv')).state_version).toBe(2);
    const current = await itemOf(b, 'tv');
    await place(b, current, { y: 9 });
    await expect.poll(async () => (await itemOf(a, 'tv')).placement_version).toBe(1);
    release();
    await done;
    await a.unroute('**/rest/v1/rpc/set_item_state');
    await closeObjects(a);
    expect(await itemOf(a, 'tv')).toMatchObject({
      tile_y: 9,
      placement_version: 1,
      state_version: 2,
    });
    let player = await itemOf(a, 'record_player');
    expect((await power(a, player, true, 'evening')).error).toBeNull();
    await expect.poll(async () => (await itemOf(b, 'record_player')).is_on).toBe(true);
    const kitchen = (await home.state()).areas.find((x) => x.template_key === 'kitchen')!;
    player = await itemOf(b, 'record_player');
    await place(b, player, { area: kitchen.id, x: 1, y: 5 });
    await expect.poll(async () => (await objectScene(a))?.media?.count).toBe(2);
    await expect.poll(async () => (await itemOf(a, 'record_player')).is_on).toBe(false);
    expect((await itemOf(a, 'record_player')).media_key).toBe('evening');
    await enter(a, 'Kitchen');
    await expect.poll(async () => (await objectScene(a))?.media?.count).toBe(1);
    player = await itemOf(a, 'record_player');
    await place(a, player, { stored: true });
    await expect.poll(async () => (await objectScene(a))?.media?.count).toBe(0);
    await enter(a, 'Living room');
    const piano = await itemOf(b, 'piano');
    await place(b, piano, { stored: true });
    await b.evaluate(async (item) => {
      const { error } = await window.__pocket.supabase.rpc('sell_item', {
        p_room: item.room_id,
        p_item: item.id,
      });
      if (error) throw error;
    }, piano);
    await expect.poll(async () => (await objectScene(a))?.media?.count).toBe(1);
    expect((await itemOf(a, 'tv')).placement_version).toBe(1);
    await captureObjectReview(a, info, 'race-reconciled', 5);
  });

  test('late track decoding cannot restart after changing rooms; return stays silent', async ({
    home,
  }, info) => {
    const a = home.a.page,
      b = home.b.page;
    await openObjects(a);
    await a.getByRole('button', { name: 'Turn on Oak record player' }).click();
    let release = () => {},
      requested = () => {},
      finished = () => {};
    const gate = new Promise<void>((r) => (release = r)),
      started = new Promise<void>((r) => (requested = r)),
      done = new Promise<void>((r) => (finished = r));
    const native = (await objectAudioProof(a)).realtime;
    if (native) {
      await listenObject(a, 'Calm');
      await closeObjects(a);
      expect((await diagnostics(a)).audio.objectLoops).toBe(1);
      await openObjects(a);
      await a.route('**/assets/audio/object-playful.wav', async (route) => {
        const response = await route.fetch();
        requested();
        await gate;
        await route.fulfill({ response });
        finished();
      });
    }
    await openObjects(b);
    await recordPlayerIsOn(b);
    await b.getByRole('combobox', { name: 'Track for Oak record player' }).selectOption('playful');
    await expect(a.getByRole('combobox', { name: 'Track for Oak record player' })).toHaveValue(
      'playful',
    );
    if (native) await started;
    await closeObjects(a);
    await enter(a, 'Kitchen');
    if (native) {
      release();
      await done;
      await a.unroute('**/assets/audio/object-playful.wav');
    }
    await settled(a);
    expect((await diagnostics(a)).audio.objectLoops).toBe(0);
    await enter(a, 'Living room');
    await openObjects(a);
    await expect(a.getByText('Not listening on this phone')).toBeVisible();
    expect((await diagnostics(a)).audio.objectLoops).toBe(0);
    await captureObjectReview(a, info, 'interrupted-track', 5);
    if (!native)
      info.annotations.push({
        type: 'native-audio-unavailable',
        description:
          'Windows WebKit: verified saved selection/navigation with no playback; Chromium covers actual delayed native decode.',
      });
  });

  test('signing out during a confirmed but delayed switch cannot restore the prior account or copy', async ({
    home,
  }) => {
    const a = home.a.page;
    let release = () => {},
      committed = () => {},
      finished = () => {};
    const gate = new Promise<void>((r) => (release = r)),
      commit = new Promise<void>((r) => (committed = r)),
      done = new Promise<void>((r) => (finished = r));
    await a.route('**/rest/v1/rpc/set_item_state', async (route) => {
      const response = await route.fetch();
      committed();
      await gate;
      await route.fulfill({ response });
      finished();
    });
    await openObjects(a);
    await a.getByRole('button', { name: 'Turn on Walnut TV' }).click();
    await commit;
    await closeObjects(a);
    await a.getByRole('button', { name: 'Settings', exact: true }).click();
    await a.getByRole('button', { name: 'Sign out', exact: true }).click();
    await expect(a.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
    release();
    await done;
    await a.unroute('**/rest/v1/rpc/set_item_state');
    expect(await a.evaluate(() => window.__pocket.session.getState().profile)).toBeNull();
    expect(await itemsOf(a)).toEqual([]);
    expect(await readSavedSnapshot(a)).toBeNull();
    expect((await diagnostics(a)).audio.objectLoops).toBe(0);
  });

  test('all eight looks and repeated room/audio use keep textures, sources, listeners and canvas bounded', async ({
    home,
  }, info) => {
    test.setTimeout(180000);
    const a = home.a.page;
    await openObjects(a);
    await a.getByRole('button', { name: 'Turn on Walnut TV' }).click();
    await a.getByRole('button', { name: 'Turn on Oak record player' }).click();
    await closeObjects(a);
    await expect.poll(async () => Boolean((await objectScene(a))?.theirs)).toBe(true);
    const before = { ...(await diagnostics(a)), render: (await objectScene(a))!.renderResources };
    const samples = [];
    for (const [i, name] of [
      'Luke',
      'Max',
      'Chloe',
      'Ella',
      'Ari',
      'Bea',
      'Kai',
      'Noor',
    ].entries()) {
      await a.getByRole('button', { name: 'Settings', exact: true }).click();
      await a.getByRole('radio', { name, exact: true }).check();
      await a.getByRole('button', { name: 'Save profile' }).click();
      await expect(a.getByRole('status').filter({ hasText: /^Saved\.$/ })).toBeVisible();
      await a.getByRole('button', { name: 'Done', exact: true }).click();
      await ready(a);
      await expect.poll(async () => (await objectScene(a))?.mine.character).toBe(`char_0${i + 1}`);
      await expect.poll(async () => Boolean((await objectScene(a))?.theirs)).toBe(true);
      await captureObjectReview(a, info, `appearance-char_0${i + 1}`, 5);
      samples.push({
        character: name,
        ...(await diagnostics(a)),
        render: (await objectScene(a))!.renderResources,
      });
    }
    for (let n = 0; n < 3; n++) {
      await openObjects(a);
      await a
        .getByRole('combobox', { name: 'Track for Oak record player' })
        .selectOption(['calm', 'playful', 'evening'][n]);
      await expect(a.getByRole('button', { name: 'Turn off Oak record player' })).toBeEnabled();
      if ((await objectAudioProof(a)).realtime) {
        await listenObject(a, ['Calm', 'Playful', 'Evening'][n]);
        await a.getByRole('button', { name: 'Stop listening', exact: true }).click();
      }
      for (let note = 0; note < 6; note++)
        await a
          .getByRole('button', {
            name: `Play ${['C', 'E', 'G'][note % 3]} on Little upright piano`,
          })
          .click();
      await closeObjects(a);
      await enter(a, 'Kitchen');
      await enter(a, 'Living room');
    }
    await settled(a);
    await expect.poll(async () => Boolean((await objectScene(a))?.theirs)).toBe(true);
    const after = { ...(await diagnostics(a)), render: (await objectScene(a))!.renderResources };
    expect(after.canvas).toBe(1);
    expect(after.render).toEqual(before.render);
    expect(after.bus).toEqual(before.bus);
    expect(after.audio.bytes).toBeLessThanOrEqual(2 * 1024 * 1024);
    expect(after.audio.objectLoops).toBe(0);
    expect(after.audio.retiringLoops).toBe(0);
    expect(after.audio.cues).toBe(0);
    expect((await objectAudioProof(a)).contexts).toBe((await objectAudioProof(a)).realtime ? 1 : 0);
    await a.setViewportSize({ width: 320, height: 568 });
    await openObjects(a);
    await captureObjectReview(a, info, 'cleanup-small-phone', 5);
    await info.attach('object-lifecycle-resource-counts', {
      body: JSON.stringify(
        { before, samples, after, capabilities: await objectAudioProof(a) },
        null,
        2,
      ),
      contentType: 'application/json',
    });
    const folder = resolve('test-results/issue-22-phase-5', info.project.name);
    await mkdir(folder, { recursive: true });
    await writeFile(
      resolve(folder, 'resources.json'),
      JSON.stringify({ before, samples, after, capabilities: await objectAudioProof(a) }, null, 2),
    );
  });
});

test.describe('saved media in the production app', () => {
  test.use({ baseURL: process.env.POCKET_E2E_PRODUCTION_URL });
  test('v5 keeps media selections silent offline; a v4 copy keeps unknown state and never writes', async ({
    home,
  }, info) => {
    test.setTimeout(150000);
    await arrangeObjectHome(home, false);
    const a = home.a.page;
    await openObjects(a);
    await a.getByRole('combobox', { name: 'Channel for Walnut TV' }).selectOption('scenery');
    await a.getByRole('button', { name: 'Turn on Walnut TV' }).click();
    await a.getByRole('combobox', { name: 'Track for Oak record player' }).selectOption('evening');
    await a.getByRole('button', { name: 'Turn on Oak record player' }).click();
    await closeObjects(a);
    await a.evaluate(() => navigator.serviceWorker.ready);
    await a.waitForLoadState('networkidle');
    await expect
      .poll(async () => {
        const s = (await readSavedSnapshot(a)) as ObjectSnapshot | null;
        return (
          s?.v === 5 &&
          s.items.some(
            (x) => x.item_key === 'record_player' && x.is_on && x.media_key === 'evening',
          )
        );
      })
      .toBe(true);
    const writes: string[] = [];
    a.on('request', (r) => {
      if (r.url().includes('/rest/v1/') && ['POST', 'PATCH', 'PUT', 'DELETE'].includes(r.method()))
        writes.push(r.method());
    });
    await openSavedOffline(home.a);
    await openObjects(a);
    await expect(a.getByRole('combobox', { name: 'Channel for Walnut TV' })).toHaveValue('scenery');
    await expect(a.getByRole('combobox', { name: 'Track for Oak record player' })).toHaveValue(
      'evening',
    );
    await expect(a.getByRole('button', { name: 'Turn off Oak record player' })).toBeDisabled();
    await expect(a.getByRole('button', { name: 'Listen here to Evening' })).toBeDisabled();
    expect((await objectAudioProof(a)).starts).toBe(0);
    await captureObjectReview(a, info, 'offline-media-controls', 5);
    await closeObjects(a);
    await captureObjectReview(a, info, 'offline-media-room', 5);
    await a.evaluate(async () => {
      await new Promise<void>((resolve, reject) => {
        const r = indexedDB.open('keyval-store');
        r.onerror = () => reject(r.error);
        r.onsuccess = () => {
          const db = r.result,
            tx = db.transaction('keyval', 'readwrite'),
            store = tx.objectStore('keyval'),
            read = store.get('pocket-home.snapshot');
          read.onsuccess = () => {
            const copy = read.result;
            copy.v = 4;
            delete copy.room.object_contract_version;
            for (const item of copy.items) {
              delete item.is_on;
              delete item.media_key;
              delete item.state_version;
            }
            store.put(copy, 'pocket-home.snapshot');
          };
          tx.oncomplete = () => {
            db.close();
            resolve();
          };
          tx.onerror = () => reject(tx.error);
        };
      });
    });
    await a.goto('about:blank');
    await a.goto('/');
    await ready(a);
    await openObjects(a);
    await expect(a.locator('p').filter({ hasText: /^State unavailable$/ })).toHaveCount(10);
    await expect(a.getByRole('combobox', { name: 'Track for Oak record player' })).toBeDisabled();
    expect((await objectAudioProof(a)).starts).toBe(0);
    expect(writes).toEqual([]);
    await captureObjectReview(a, info, 'legacy-media-controls', 5);
    await home.a.context.setOffline(false);
    home.a.resumeRealtime();
    await a.reload();
    await ready(a);
    await openObjects(a);
    await expect(a.getByRole('combobox', { name: 'Track for Oak record player' })).toHaveValue(
      'evening',
    );
    await expect(a.getByRole('button', { name: 'Turn off Oak record player' })).toBeEnabled();
    expect((await objectAudioProof(a)).starts).toBe(0);
  });
});
