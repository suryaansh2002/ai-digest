import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// A stand-in for supabase-js's channel with the one behaviour that matters here, verified against
// the real client: removeChannel() reports `CLOSED` to the subscribe callback *synchronously* when
// the channel cannot push (not joined, or the socket is down), and a round trip later when it can.
const fake = vi.hoisted(() => {
  class FakeChannel {
    state = 'joining';
    cb: ((status: string) => void) | null = null;
    changes = new Map<string, (payload: unknown) => void>();
    people: Record<string, unknown[]> = {};
    sync: (() => void) | null = null;
    on(kind: string, filter: Record<string, string>, callback: (payload: unknown) => void) {
      if (kind === 'postgres_changes' && filter.table) this.changes.set(filter.table, callback);
      if (kind === 'presence') this.sync = () => callback({});
      return this;
    }
    subscribe(cb: (status: string) => void) {
      this.cb = cb;
      return this;
    }
    presenceState() {
      return this.people;
    }
    track = vi.fn();
    send() {}
    emit(status: string) {
      if (status === 'SUBSCRIBED') this.state = 'joined';
      this.cb?.(status);
    }
  }
  const channels: FakeChannel[] = [];
  const tables: string[] = [];
  return {
    channels,
    tables,
    supabase: {
      // realtime refreshes the room row on every (re)subscribe: answer with no data
      from: (table: string) => {
        tables.push(table);
        const query = {
          select: () => query,
          eq: () => query,
          single: () => Promise.resolve({ data: null, error: null }),
        };
        return query;
      },
      channel: () => {
        const channel = new FakeChannel();
        channels.push(channel);
        return channel;
      },
      removeChannel: (channel: FakeChannel) => {
        const canPush = channel.state === 'joined';
        channel.state = 'closed';
        if (canPush) queueMicrotask(() => channel.cb?.('CLOSED'));
        else channel.cb?.('CLOSED');
        return Promise.resolve('ok');
      },
    },
  };
});

vi.mock('../src/data/supabase', () => ({ supabase: fake.supabase }));
// The arrival check (issue #98) has its own tests; here it must not leave a timer behind.
vi.mock('../src/data/arrival', () => ({ scheduleArrival: () => () => undefined }));
vi.mock('../src/data/items', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../src/data/items')>()),
  applyItemChange: () => undefined,
  fetchItems: () => Promise.resolve(),
}));
vi.mock('../src/data/pets', () => ({
  fetchPets: () => Promise.resolve(),
  onEggChange: () => undefined,
  onPetChange: () => undefined,
}));
vi.mock('../src/data/quests', () => ({
  fetchQuests: () => Promise.resolve(),
  onPostInserted: () => undefined,
  onReactionChange: () => undefined,
}));
vi.mock('../src/data/areas', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../src/data/areas')>()),
  loadAreas: vi.fn(async () => false),
}));

vi.mock('../src/data/games', () => ({
  fetchGames: vi.fn(() => Promise.resolve()),
  flushPending: vi.fn(() => Promise.resolve(0)),
  onScoreChange: () => undefined,
  onSessionChange: () => undefined,
}));

import { fetchGames, flushPending } from '../src/data/games';
import { useLive } from '../src/data/live';
import { startRealtime } from '../src/data/realtime';
import { useSession } from '../src/data/session';
import { makeProfile, makeRoom } from './fixtures/room';
import { loadAreas, useAreas } from '../src/data/areas';
import { deferred } from './support/http';
import { bus } from '../src/game/bus';

const me = { user_id: 'me', display_name: 'Me', character_key: 'char_01', accent_color: '#ffffff' };

function returnToTheApp() {
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' });
  document.dispatchEvent(new Event('visibilitychange'));
}

let stop: () => void;
let seen: string[];
let unwatch: () => void;

beforeEach(() => {
  useSession.setState({
    status: 'ready',
    room: makeRoom({ id: 'room-1' }),
    profile: makeProfile({ id: me.user_id }),
    fromSnapshot: false,
  });
  vi.useFakeTimers();
  fake.channels.length = 0;
  fake.tables.length = 0;
  useLive.setState({ partner: null, connection: 'connecting' });
  seen = [];
  unwatch = useLive.subscribe((s) => seen.push(s.connection));
  stop = startRealtime('room-1', me);
});
afterEach(() => {
  stop();
  expect(vi.getTimerCount()).toBe(0); // The channel owns and disposes its one furniture lease ticker.
  unwatch();
  vi.useRealTimers();
});

describe('realtime connection state', () => {
  it.each(['signed out', 'saved copy'])('clears its own cached partner on %s teardown', (exit) => {
    useLive.setState({ connection: 'connected', partner: { ...me, user_id: 'partner' } });
    if (exit === 'signed out') useSession.setState({ profile: null, room: null });
    else useSession.setState({ fromSnapshot: true });
    stop();
    expect(useLive.getState()).toMatchObject({ connection: 'connecting', partner: null });
  });
  it('does not clear the new account partner when an older account tears down late', () => {
    useSession.setState({ profile: makeProfile({ id: 'new-account' }) });
    const peer = { ...me, user_id: 'new-partner', area_id: 'new-room' };
    useLive.setState({ connection: 'connected', partner: peer });
    stop();
    expect(useLive.getState()).toMatchObject({ connection: 'connected', partner: peer });
  });
  it('expires a departed partner and ignores a replaced channel presence sync', () => {
    useSession.setState({ members: [makeProfile({ id: 'partner' })] });
    const old = fake.channels[0],
      peer = { ...me, user_id: 'partner', area_id: 'kitchen' };
    old.emit('SUBSCRIBED');
    old.people = { partner: [peer] };
    old.sync?.();
    expect(useLive.getState().partner).toEqual(peer);
    old.people = {};
    old.sync?.();
    expect(useLive.getState().partner).toBeNull();
    returnToTheApp();
    fake.channels[1].emit('SUBSCRIBED');
    old.people = { partner: [peer] };
    old.sync?.();
    expect(useLive.getState().partner).toBeNull();
    fake.channels[1].people = { partner: [{ ...peer, area_id: 'bedroom' }] };
    fake.channels[1].sync?.();
    expect(useLive.getState().partner?.area_id).toBe('bedroom');
  });
  it('disposes every area/bus/visibility subscription across repeated mounts', () => {
    stop();
    const offArea = vi.fn(),
      offBus = vi.fn();
    const areaSubscribe = useAreas.subscribe,
      busOn = bus.on;
    vi.spyOn(useAreas, 'subscribe').mockImplementation((listener) => {
      const off = areaSubscribe(listener);
      return () => {
        offArea();
        off();
      };
    });
    vi.spyOn(bus, 'on').mockImplementation((event, listener) => {
      const off = busOn(event, listener);
      return () => {
        offBus();
        return off();
      };
    });
    const add = vi.spyOn(document, 'addEventListener'),
      remove = vi.spyOn(document, 'removeEventListener');
    for (let n = 0; n < 12; n++) {
      const end = startRealtime('room-1', me);
      fake.channels.at(-1)!.emit('CHANNEL_ERROR');
      end();
      expect(vi.getTimerCount()).toBe(0);
    }
    // Realtime and the furniture session each subscribe to areas once per mount, and each must release it.
    expect(offArea).toHaveBeenCalledTimes(24);
    expect(offBus).toHaveBeenCalledTimes(36);
    const added = add.mock.calls.filter(([name]) => name === 'visibilitychange');
    const removed = remove.mock.calls.filter(([name]) => name === 'visibilitychange');
    expect(removed).toEqual(added);
    returnToTheApp();
    vi.advanceTimersByTime(60000);
    expect(fake.channels).toHaveLength(13);
  });
  it('does not clear a newer account presence when an old foreground callback runs', () => {
    useSession.setState({ profile: makeProfile({ id: 'new-account' }) });
    const peer = { ...me, user_id: 'new-partner', area_id: 'new-room' };
    useLive.setState({ connection: 'connected', partner: peer });
    returnToTheApp();
    expect(fake.channels).toHaveLength(1);
    expect(useLive.getState()).toMatchObject({ connection: 'connected', partner: peer });
  });
  it.each(['drop', 'foreground'])(
    'clears cached partner presence on %s until a fresh presence sync',
    (event) => {
      fake.channels[0].emit('SUBSCRIBED');
      useLive.setState({ partner: { ...me, user_id: 'partner', area_id: 'old-room' } });
      if (event === 'drop') {
        fake.channels[0].emit('CHANNEL_ERROR');
        vi.advanceTimersByTime(1000);
      } else returnToTheApp();
      expect(useLive.getState().partner).toBeNull();
      fake.channels[1].emit('SUBSCRIBED');
      expect(useLive.getState().connection).toBe('connected');
      expect(useLive.getState().partner).toBeNull();
    },
  );
  it('announces a fresh writer once without queuing another idle Presence checkpoint', async () => {
    fake.channels[0].emit('SUBSCRIBED');
    await vi.advanceTimersByTimeAsync(3000);
    expect(fake.channels[0].track).toHaveBeenCalledTimes(1);
  });
  it('bounds presence bursts and sends the newest visit instead of every intermediate update', async () => {
    const channel = fake.channels[0];
    channel.emit('SUBSCRIBED');
    await vi.advanceTimersByTimeAsync(0);
    for (let n = 0; n < 20; n++)
      useAreas.setState({ activeAreaId: `area-${n}`, viewEpoch: `visit-${n}` });
    expect(channel.track).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1000);
    expect(channel.track).toHaveBeenCalledTimes(2);
    expect(channel.track).toHaveBeenLastCalledWith(
      expect.objectContaining({ area_id: 'area-19', view_epoch: 'visit-19' }),
    );
    useAreas.setState({ viewEpoch: 'pending-at-stop' });
    stop();
    await vi.advanceTimersByTimeAsync(2000);
    expect(channel.track).toHaveBeenCalledTimes(2);
  });
  it('does not start a queued area resync after connectivity is lost', async () => {
    const first = deferred<boolean>();
    vi.mocked(loadAreas).mockReturnValueOnce(first.promise).mockResolvedValue(false);
    fake.channels[0].changes.get('areas')?.({});
    fake.channels[0].changes.get('areas')?.({});
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    first.resolve(false);
    await vi.waitFor(() => expect(loadAreas).toHaveBeenCalledTimes(1));
  });
  it('refreshes again when a room change arrives during an earlier metadata read', async () => {
    const first = deferred<boolean>();
    vi.mocked(loadAreas).mockReturnValueOnce(first.promise).mockResolvedValue(false);
    fake.channels[0].changes.get('areas')?.({});
    fake.channels[0].changes.get('areas')?.({});
    expect(loadAreas).toHaveBeenCalledTimes(1);
    first.resolve(false);
    await vi.waitFor(() => expect(loadAreas).toHaveBeenCalledTimes(2));
  });
  it('connects, and reports reconnecting only for a real drop', () => {
    fake.channels[0].emit('SUBSCRIBED');
    expect(useLive.getState().connection).toBe('connected');
    fake.channels[0].state = 'errored';
    fake.channels[0].emit('CHANNEL_ERROR');
    expect(useLive.getState().connection).toBe('reconnecting');
  });

  it('refreshes the room row each time it (re)subscribes, so missed coin changes arrive', () => {
    fake.channels[0].emit('SUBSCRIBED');
    expect(fake.tables).toContain('rooms');
  });

  it('reloads the mini-games and sends scores played offline each time it (re)subscribes', () => {
    fake.channels[0].emit('SUBSCRIBED');
    expect(fetchGames).toHaveBeenCalledWith('room-1');
    expect(flushPending).toHaveBeenCalledOnce();
  });

  it('retries after a drop and ends connected with no stray retry queued', () => {
    fake.channels[0].emit('SUBSCRIBED');
    fake.channels[0].state = 'errored';
    fake.channels[0].emit('CHANNEL_ERROR');
    vi.advanceTimersByTime(1000);
    expect(fake.channels).toHaveLength(2);
    fake.channels[1].emit('SUBSCRIBED');
    expect(useLive.getState().connection).toBe('connected');
    // Replacing the dead channel reports CLOSED for it synchronously; that must not queue another retry.
    expect(vi.getTimerCount()).toBe(1); // One bounded lease ticker; no reconnect retry remains.
  });

  it('never flashes "reconnecting" when the app rebuilds a channel that cannot push (iOS resume)', () => {
    fake.channels[0].emit('SUBSCRIBED');
    expect(useLive.getState().connection).toBe('connected');
    // iOS suspended the socket in the background; the library can no longer push on this channel.
    fake.channels[0].state = 'closed';
    returnToTheApp();
    expect(fake.channels).toHaveLength(2);
    expect(seen).not.toContain('reconnecting');
    fake.channels[1].emit('SUBSCRIBED');
    expect(useLive.getState().connection).toBe('connected');
    expect(vi.getTimerCount()).toBe(1); // One bounded lease ticker; no reconnect retry remains.
  });

  it('ignores the late CLOSED of a healthy channel that was replaced', async () => {
    fake.channels[0].emit('SUBSCRIBED');
    returnToTheApp();
    fake.channels[1].emit('SUBSCRIBED');
    await Promise.resolve(); // the old channel's CLOSED arrives after a round trip
    expect(seen).not.toContain('reconnecting');
    expect(useLive.getState().connection).toBe('connected');
  });
});
