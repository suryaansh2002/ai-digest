import { test, expect, ready, itemsOf } from './helpers';
import { captureObjectReview } from './object-review-capture';
import { canvasTile } from './offline-helpers';
import {
  objectScene as scene,
  objectAudioProof as audio,
  openObjects as open,
  closeObjects as close,
  listenObject as listen,
  arrangeObjectHome,
  recordPlayerIsOn,
} from './object-helpers';

test.use({ debugOverlay: false, hasTouch: true, arrivalNotifications: false });
test.beforeEach(async ({ home }) => arrangeObjectHome(home));

test('three channels and tracks save while OFF, sync and persist; all new purchases use approved prices', async ({
  home,
}, info) => {
  const a = home.a.page,
    b = home.b.page;
  await open(a);
  for (const channel of ['aquarium', 'scenery', 'programme']) {
    await a.getByRole('combobox', { name: 'Channel for Walnut TV' }).selectOption(channel);
    await expect
      .poll(async () => (await itemsOf(b)).find((x) => x.item_key === 'tv')?.media_key)
      .toBe(channel);
    expect((await itemsOf(a)).find((x) => x.item_key === 'tv')?.is_on).toBe(false);
  }
  await a.getByRole('button', { name: 'Turn on Walnut TV' }).click();
  for (const channel of ['aquarium', 'scenery', 'programme']) {
    await a.getByRole('combobox', { name: 'Channel for Walnut TV' }).selectOption(channel);
    await expect
      .poll(async () =>
        (await scene(a)).media?.items
          .find((x) => x.key === 'tv')
          ?.frame.startsWith(`tv_${channel}_`),
      )
      .toBe(true);
    await close(a);
    await captureObjectReview(a, info, `channel-${channel}`, 4);
    await open(a);
  }
  for (const track of ['calm', 'playful', 'evening']) {
    await a.getByRole('combobox', { name: 'Track for Oak record player' }).selectOption(track);
    await expect
      .poll(async () => (await itemsOf(b)).find((x) => x.item_key === 'record_player')?.media_key)
      .toBe(track);
    expect((await itemsOf(a)).find((x) => x.item_key === 'record_player')?.is_on).toBe(false);
  }
  expect((await audio(b)).starts).toBe(0);
  await a.reload();
  await ready(a);
  await open(a);
  await expect(a.getByRole('combobox', { name: 'Channel for Walnut TV' })).toHaveValue('programme');
  await expect(a.getByRole('combobox', { name: 'Track for Oak record player' })).toHaveValue(
    'evening',
  );
  expect((await audio(a)).starts).toBe(0);
  await a.evaluate(async () => {
    const s = window.__pocket;
    for (const key of ['tv', 'record_player', 'piano']) {
      const { error } = await s.supabase.rpc('buy_item', {
        p_room: s.session.getState().room!.id,
        p_item_key: key,
      });
      if (error) throw error;
    }
  });
  expect((await home.state()).rooms[0].coins).toBe(1630);
});

test('explicit local listening follows partner track changes, replaces one loop, stops and never autoplays', async ({
  home,
}, info) => {
  const a = home.a.page,
    b = home.b.page;
  await open(a);
  await a.getByRole('button', { name: 'Turn on Oak record player' }).click();
  await expect(a.getByRole('button', { name: 'Turn off Oak record player' })).toBeEnabled();
  if (!(await audio(a)).realtime) {
    await a.getByRole('button', { name: 'Listen here to Calm' }).click();
    await expect(a.getByText('Sound unavailable. Tap Listen here to try again.')).toBeVisible();
    await captureObjectReview(a, info, 'local-listening', 4);
    expect((await audio(a)).starts).toBe(0);
    await open(b);
    await recordPlayerIsOn(b);
    await b.getByRole('combobox', { name: 'Track for Oak record player' }).selectOption('evening');
    await expect(a.getByRole('combobox', { name: 'Track for Oak record player' })).toHaveValue(
      'evening',
    );
    expect((await audio(a)).starts).toBe(0);
    info.annotations.push({
      type: 'native-audio-unavailable',
      description:
        'Windows WebKit has no realtime Web Audio constructor; verified unavailable controls and silent shared updates, not native playback.',
    });
    return;
  }
  await listen(a, 'Calm');
  expect((await audio(b)).starts).toBe(0);
  await captureObjectReview(a, info, 'local-listening', 4);
  await open(b);
  await recordPlayerIsOn(b);
  for (const track of ['playful', 'evening']) {
    await b.getByRole('combobox', { name: 'Track for Oak record player' }).selectOption(track);
    await expect(a.getByText(`Listening to ${track} on this phone`)).toBeVisible();
    expect((await audio(a)).active).toBe(1);
    expect((await audio(b)).starts).toBe(0);
    await expect(a.getByRole('combobox', { name: 'Track for Oak record player' })).toHaveValue(
      track,
    );
  }
  expect((await audio(a)).contexts).toBe(1);
  await a.getByRole('button', { name: 'Stop listening', exact: true }).click();
  expect((await audio(a)).active).toBe(0);
  await b.getByRole('combobox', { name: 'Track for Oak record player' }).selectOption('calm');
  await expect(a.getByRole('combobox', { name: 'Track for Oak record player' })).toHaveValue(
    'calm',
  );
  expect((await audio(a)).active).toBe(0);
  await a.reload();
  await ready(a);
  expect((await audio(a)).starts).toBe(0);
});

test('piano touch and controls preserve walking; native flips, reduced motion and small-phone controls', async ({
  home,
}, info) => {
  const a = home.a.page;
  const piano = (await itemsOf(a)).find((x) => x.item_key === 'piano')!;
  const point = await canvasTile(a, { x: 11, y: 8 });
  await a.touchscreen.tap(point.x, point.y);
  await expect
    .poll(async () => (await scene(a)).media?.items.find((x) => x.id === piano.id)?.remaining ?? 0)
    .toBeGreaterThan(0);
  await open(a);
  await a.getByRole('button', { name: 'Play G on Little upright piano' }).click();
  await captureObjectReview(a, info, 'piano-controls', 4);
  await close(a);
  await a.evaluate(async () => {
    const s = window.__pocket;
    for (const item of s.items
      .getState()
      .items.filter((x) => ['tv', 'record_player', 'piano'].includes(x.item_key))) {
      const { error } = await s.supabase.rpc('set_item_placement_v2', {
        p_room: item.room_id,
        p_item: item.id,
        p_area: item.area_id,
        p_is_placed: true,
        p_tile_x: item.tile_x,
        p_tile_y: item.tile_y,
        p_flipped: true,
        p_rotation: 0,
        p_expected_version: item.placement_version,
      });
      if (error) throw error;
    }
    const { error } = await s.supabase
      .from('profiles')
      .update({ character_key: 'char_05' })
      .eq('id', s.session.getState().profile.id);
    if (error) throw error;
  });
  await a.reload();
  await ready(a);
  await a.emulateMedia({ reducedMotion: 'reduce' });
  await open(a);
  await a.getByRole('button', { name: 'Turn on Walnut TV' }).click();
  await a.getByRole('button', { name: 'Turn on Oak record player' }).click();
  await close(a);
  await expect.poll(async () => (await scene(a)).media?.reduced).toBe(true);
  await captureObjectReview(a, info, 'flipped-reduced', 4);
  await a.setViewportSize({ width: 320, height: 568 });
  await open(a);
  await captureObjectReview(a, info, 'small-phone', 4);
  const targets = await a
    .getByRole('dialog')
    .locator('button:visible,select:visible')
    .evaluateAll((nodes) =>
      nodes.map((n) => ({
        w: n.getBoundingClientRect().width,
        h: n.getBoundingClientRect().height,
      })),
    );
  expect(targets.every((t) => t.w >= 44 && t.h >= 44)).toBe(true);
  await close(a);
  const floor = await canvasTile(a, { x: 14, y: 10 });
  await a.touchscreen.tap(floor.x, floor.y);
  await expect.poll(async () => Math.abs((await scene(a)).mine.x - 232)).toBeLessThan(1);
});

test('music stops on room exit and mute; all six production clips decode with audible non-clipping PCM', async ({
  home,
}, info) => {
  const a = home.a.page;
  await open(a);
  await a.getByRole('button', { name: 'Turn on Oak record player' }).click();
  if ((await audio(a)).realtime) await listen(a, 'Calm');
  await close(a);
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await a.getByRole('button', { name: /^Enter Kitchen \(/ }).click();
  await expect.poll(async () => (await audio(a)).active).toBe(0);
  await a.getByRole('button', { name: 'Rooms', exact: true }).click();
  await a.getByRole('button', { name: /^Enter Living room \(/ }).click();
  expect((await audio(a)).active).toBe(0);
  await open(a);
  if ((await audio(a)).realtime) await listen(a, 'Calm');
  await close(a);
  await a.getByRole('button', { name: 'Settings', exact: true }).click();
  await a.getByRole('switch', { name: 'Sound effects' }).uncheck();
  expect((await audio(a)).active).toBe(0);
  await a.getByRole('switch', { name: 'Sound effects' }).check();
  expect((await audio(a)).active).toBe(0);
  await a.getByRole('button', { name: 'Done', exact: true }).click();
  await expect.poll(async () => (await scene(a))?.media?.count).toBe(3);
  await a.setViewportSize({ width: 844, height: 390 });
  await captureObjectReview(a, info, 'media-landscape', 4);
  if (!(await audio(a)).offline) {
    info.annotations.push({
      type: 'native-audio-unavailable',
      description:
        'Windows WebKit has no native OfflineAudioContext; no PCM pass claimed. Room/settings and visual checks completed.',
    });
    return;
  }
  const levels = await a.evaluate(async () => {
    const results = [];
    for (const name of ['calm', 'playful', 'evening', 'piano-c', 'piano-e', 'piano-g']) {
      const Offline =
        window.OfflineAudioContext ??
        (window as unknown as { webkitOfflineAudioContext: typeof OfflineAudioContext })
          .webkitOfflineAudioContext;
      const context = new Offline(1, 1, 48000),
        bytes = await (await fetch(`/assets/audio/object-${name}.wav`)).arrayBuffer();
      const buffer = await context.decodeAudioData(bytes),
        samples = buffer.getChannelData(0);
      let peak = 0,
        sum = 0;
      for (const value of samples) {
        peak = Math.max(peak, Math.abs(value));
        sum += value * value;
      }
      results.push({ name, duration: buffer.duration, peak, rms: Math.sqrt(sum / samples.length) });
    }
    return results;
  });
  expect(levels).toHaveLength(6);
  for (const clip of levels) {
    expect(clip.peak).toBeLessThan(1);
    expect(clip.rms).toBeGreaterThan(0.01);
    expect(clip.duration).toBeLessThanOrEqual(8.1);
  }
  await info.attach('object-decoded-levels', {
    body: JSON.stringify(levels, null, 2),
    contentType: 'application/json',
  });
});
