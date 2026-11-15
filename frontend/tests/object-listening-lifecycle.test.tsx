import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { componentHome } from './support/components';
import { makeItem } from './fixtures/data';
import { deferred } from './support/http';
import { useItems } from '../src/data/items';
import { useAreas } from '../src/data/areas';
import { useSession } from '../src/data/session';
import { useSettings } from '../src/lib/settings';
import { useEdit } from '../src/features/decorate/editStore';
import { objectAudio, resetAudioFeedback } from '../src/lib/sound';
import {
  attachObjectListening,
  listenToObject,
  stopObjectListening,
  useObjectListening,
} from '../src/features/room/objectListening';

const player = (patch = {}) =>
  makeItem({
    item_key: 'record_player',
    rotation: 0,
    placement_version: 0,
    is_on: true,
    media_key: null,
    state_version: 0,
    ...patch,
  });
let detach: () => void;
beforeEach(() => {
  componentHome();
  useItems.setState({ items: [player()] });
  vi.spyOn(objectAudio, 'ready').mockReturnValue(true);
  vi.spyOn(objectAudio, 'start').mockReturnValue(true);
  vi.spyOn(objectAudio, 'prepare').mockResolvedValue(true);
  vi.spyOn(objectAudio, 'stop').mockImplementation(() => {});
  stopObjectListening();
  detach = attachObjectListening();
});
afterEach(() => detach());

it('finishes cold preparation when a default track becomes the same explicitly saved track', async () => {
  const loaded = deferred<boolean>();
  vi.mocked(objectAudio.ready).mockReturnValue(false);
  vi.mocked(objectAudio.prepare).mockReturnValue(loaded.promise);
  const request = listenToObject(player().id);
  useItems.setState({ items: [player({ media_key: 'calm', state_version: 1 })] });
  loaded.resolve(true);
  await request;
  expect(useObjectListening.getState().status).toBe('ready');
  expect(objectAudio.start).not.toHaveBeenCalled();
});

it.each([
  'edit',
  'account',
  'hidden',
  'mute',
  'zero volume',
  'detach',
  'sold',
  'transfer',
  'uncertain',
])('drops a late track decode after %s, without restarting sound', async (mode) => {
  await listenToObject(player().id);
  const loaded = deferred<boolean>();
  vi.mocked(objectAudio.prepare).mockReturnValue(loaded.promise);
  useItems.setState({ items: [player({ media_key: 'playful', state_version: 1 })] });
  if (mode === 'edit') useEdit.setState({ editing: true });
  if (mode === 'account') useSession.setState({ profile: null });
  if (mode === 'hidden') {
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
    document.dispatchEvent(new Event('visibilitychange'));
  }
  if (mode === 'mute') useSettings.setState({ sound: false });
  if (mode === 'zero volume') useSettings.setState({ effectsVolume: 0 });
  if (mode === 'detach') {
    detach();
    detach = () => {};
  }
  if (mode === 'sold') useItems.setState({ items: [] });
  if (mode === 'transfer')
    useItems.setState({
      items: [player({ area_id: 'other-area', is_on: false, state_version: 2 })],
    });
  if (mode === 'uncertain') useItems.setState({ unconfirmed: { [player().id]: 'lost-response' } });
  loaded.resolve(true);
  await loaded.promise;
  await Promise.resolve();
  expect(useObjectListening.getState().status).toBe('idle');
  expect(objectAudio.start).toHaveBeenCalledTimes(1);
});

it('follows only the newest of two out-of-order track decodes', async () => {
  await listenToObject(player().id);
  const older = deferred<boolean>(),
    newer = deferred<boolean>();
  vi.mocked(objectAudio.prepare)
    .mockReturnValueOnce(older.promise)
    .mockReturnValueOnce(newer.promise);
  useItems.setState({ items: [player({ media_key: 'playful', state_version: 1 })] });
  useItems.setState({ items: [player({ media_key: 'evening', state_version: 2 })] });
  newer.resolve(true);
  await newer.promise;
  await Promise.resolve();
  older.resolve(true);
  await older.promise;
  await Promise.resolve();
  expect(useObjectListening.getState()).toMatchObject({ status: 'listening', track: 'evening' });
  expect(objectAudio.start).toHaveBeenCalledTimes(2);
  expect(objectAudio.start).toHaveBeenLastCalledWith('object-evening', expect.any(Number));
});

it('retains consent through a same-room placement update without another audio source', async () => {
  await listenToObject(player().id);
  useItems.setState({ items: [player({ tile_x: 4, placement_version: 1 })] });
  expect(useObjectListening.getState().status).toBe('listening');
  expect(objectAudio.start).toHaveBeenCalledTimes(1);
  expect(useAreas.getState().activeAreaId).toBe(player().area_id);
});

it('keeps consent and follows the next confirmed track after dismissing a menu', async () => {
  await listenToObject(player().id);
  resetAudioFeedback();
  expect(useObjectListening.getState().status).toBe('listening');
  useItems.setState({ items: [player({ media_key: 'evening', state_version: 1 })] });
  await vi.waitFor(() =>
    expect(objectAudio.start).toHaveBeenLastCalledWith(
      'object-evening',
      objectAudio.captureScope(),
    ),
  );
  expect(useObjectListening.getState().status).toBe('listening');
});
