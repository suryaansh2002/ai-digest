import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { componentHome } from './support/components';
import { makeItem } from './fixtures/data';
import { deferred } from './support/http';
import { useItems } from '../src/data/items';
import { useAreas } from '../src/data/areas';
import { useOnline } from '../src/lib/online';
import { objectAudio, captureAudioScope } from '../src/lib/sound';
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
  vi.spyOn(objectAudio, 'prepare').mockResolvedValue(true);
  vi.spyOn(objectAudio, 'start').mockReturnValue(true);
  vi.spyOn(objectAudio, 'stop').mockImplementation(() => {});
  stopObjectListening();
  detach = attachObjectListening();
});
afterEach(() => detach());
it('never starts on mount, partner power, reload or an unrelated store update', () => {
  useItems.setState({ items: [player({ state_version: 1 })] });
  expect(objectAudio.start).not.toHaveBeenCalled();
  expect(useObjectListening.getState().status).toBe('idle');
});
it('requires a second explicit tap after a cold decode, never delayed autoplay', async () => {
  const loaded = deferred<boolean>();
  vi.mocked(objectAudio.ready).mockReturnValue(false);
  vi.mocked(objectAudio.prepare).mockReturnValue(loaded.promise);
  const pending = listenToObject(player().id);
  expect(useObjectListening.getState().status).toBe('preparing');
  loaded.resolve(true);
  await pending;
  expect(useObjectListening.getState().status).toBe('ready');
  expect(objectAudio.start).not.toHaveBeenCalled();
  vi.mocked(objectAudio.ready).mockReturnValue(true);
  await listenToObject(player().id);
  expect(objectAudio.start).toHaveBeenCalledWith('object-calm', captureAudioScope());
});
it('only the already-listening phone follows a confirmed track change', async () => {
  await listenToObject(player().id);
  useItems.setState({ items: [player({ media_key: 'evening', state_version: 1 })] });
  await vi.waitFor(() =>
    expect(objectAudio.start).toHaveBeenLastCalledWith('object-evening', captureAudioScope()),
  );
  expect(useObjectListening.getState().status).toBe('listening');
});
it('rejects a late obsolete track decode and stops after storage', async () => {
  await listenToObject(player().id);
  const loaded = deferred<boolean>();
  vi.mocked(objectAudio.prepare).mockReturnValue(loaded.promise);
  useItems.setState({ items: [player({ media_key: 'playful', state_version: 1 })] });
  useItems.setState({ items: [player({ is_placed: false, is_on: false, state_version: 2 })] });
  loaded.resolve(true);
  await loaded.promise;
  await Promise.resolve();
  expect(objectAudio.start).toHaveBeenCalledTimes(1);
  expect(useObjectListening.getState().status).toBe('idle');
});
it.each(['room', 'offline', 'off'])(
  'stops on %s and does not resume automatically',
  async (mode) => {
    await listenToObject(player().id);
    if (mode === 'room') useAreas.setState({ viewEpoch: 'new-view' });
    if (mode === 'offline') useOnline.setState({ online: false });
    if (mode === 'off') useItems.setState({ items: [player({ is_on: false, state_version: 1 })] });
    expect(useObjectListening.getState().status).toBe('idle');
    useOnline.setState({ online: true });
    useItems.setState({ items: [player({ state_version: 2 })] });
    expect(objectAudio.start).toHaveBeenCalledTimes(1);
  },
);
it('ignores the cold preparation reply after leaving its view', async () => {
  const loaded = deferred<boolean>();
  vi.mocked(objectAudio.ready).mockReturnValue(false);
  vi.mocked(objectAudio.prepare).mockReturnValue(loaded.promise);
  const pending = listenToObject(player().id);
  useAreas.setState({ viewEpoch: 'another-visit' });
  loaded.resolve(true);
  await pending;
  expect(useObjectListening.getState().status).toBe('idle');
  expect(objectAudio.start).not.toHaveBeenCalled();
});

it('replaces this phone’s player without changing either shared power state', async () => {
  useItems.setState({ items: [player(), player({ id: 'second-player', media_key: 'evening' })] });
  await listenToObject(player().id);
  await listenToObject('second-player');
  expect(useObjectListening.getState().item).toBe('second-player');
  expect(objectAudio.start).toHaveBeenLastCalledWith('object-evening', captureAudioScope());
  expect(useItems.getState().items.every((item) => item.is_on)).toBe(true);
  expect(fetch).not.toHaveBeenCalled();
});
