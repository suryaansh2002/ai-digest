import { set } from 'idb-keyval';
import { expect, it, onTestFinished, vi } from 'vitest';
import type { StoreApi } from 'zustand';
import { useItems } from '../src/data/items';
import { startSnapshotting } from '../src/data/offline';
import { usePets } from '../src/data/pets';
import { useQuests } from '../src/data/quests';
import { useSession } from '../src/data/session';
import { makeProfile, makeRoom } from './fixtures/room';
import { seedAreas } from './fixtures/areas';
import { useAreas } from '../src/data/areas';

// Persistence is exercised against in-memory IndexedDB in snapshot-storage.test.ts.
// Mock this boundary here so scheduler timers do not also drive IndexedDB tasks.
vi.mock('idb-keyval', () => ({ get: vi.fn(), set: vi.fn() }));

function cleanSubscriptionsAfterTest<T>(store: StoreApi<T>) {
  const subscribe = store.subscribe;
  vi.spyOn(store, 'subscribe').mockImplementation((listener) => {
    const unsubscribe = subscribe(listener);
    onTestFinished(unsubscribe);
    return unsubscribe;
  });
}

it('debounces snapshots and never overwrites the saved copy with offline data', async () => {
  vi.mocked(set).mockResolvedValue(undefined);
  const connection = { onLine: true };
  vi.stubGlobal('navigator', connection);
  vi.useFakeTimers();
  cleanSubscriptionsAfterTest(useSession);
  cleanSubscriptionsAfterTest(useItems);
  cleanSubscriptionsAfterTest(usePets);
  cleanSubscriptionsAfterTest(useQuests);
  cleanSubscriptionsAfterTest(useAreas);
  seedAreas();
  useItems.setState({ items: [], loaded: true });
  usePets.setState({ pets: [], eggs: [], loaded: true });
  useQuests.setState({ posts: [], reactions: [], loaded: true });
  startSnapshotting();
  // Repeated startup must not add another set of subscriptions.
  startSnapshotting();
  expect(useSession.subscribe).toHaveBeenCalledOnce();
  useSession.setState({
    status: 'ready',
    profile: makeProfile(),
    room: makeRoom(),
    fromSnapshot: false,
  });
  await vi.advanceTimersByTimeAsync(1499);
  expect(set).not.toHaveBeenCalled();
  useSession.setState({ room: makeRoom({ coins: 210 }) });
  await vi.advanceTimersByTimeAsync(1499);
  expect(set).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(1);
  expect(set).toHaveBeenCalledOnce();
  expect(set).toHaveBeenCalledWith(
    'pocket-home.snapshot',
    expect.objectContaining({ room: expect.objectContaining({ coins: 210 }) }),
  );
  connection.onLine = false;
  useSession.setState({ room: makeRoom({ coins: 999 }) });
  await vi.advanceTimersByTimeAsync(1500);
  expect(set).toHaveBeenCalledOnce();
  connection.onLine = true;
  useSession.setState({ fromSnapshot: true });
  await vi.advanceTimersByTimeAsync(1500);
  expect(set).toHaveBeenCalledOnce();
});
