import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// A stand-in for supabase-js's channel with the one behaviour that matters here, verified against
// the real client: removeChannel() reports `CLOSED` to the subscribe callback *synchronously* when
// the channel cannot push (not joined, or the socket is down), and a round trip later when it can.
const fake = vi.hoisted(() => {
  class FakeChannel {
    state = 'joining';
    cb: ((status: string) => void) | null = null;
    changes = new Map<string, (payload: unknown) => void>();
    on(kind: string, filter: Record<string, string>, callback: (payload: unknown) => void) {
      if (kind === 'postgres_changes' && filter.table) this.changes.set(filter.table, callback);
      return this;
    }
    subscribe(cb: (status: string) => void) {
      this.cb = cb;
      return this;
    }
    presenceState() {
      return {};
    }
    track() {}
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
vi.mock('../src/data/items', () => ({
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
import { loadAreas } from '../src/data/areas';
import { deferred } from './support/http';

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
  unwatch();
  vi.useRealTimers();
});

describe('realtime connection state', () => {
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
    expect(vi.getTimerCount()).toBe(0);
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
    expect(vi.getTimerCount()).toBe(0);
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
