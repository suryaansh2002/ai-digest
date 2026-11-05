import 'fake-indexeddb/auto';
import { clear, set } from 'idb-keyval';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { refreshRoom, retryLoad, useSession } from '../src/data/session';
import { loadSnapshot } from '../src/data/offline';
import { supabase } from '../src/data/supabase';
import { makeAuthSession } from './fixtures/auth';
import { makeSnapshot } from './fixtures/data';
import { makeProfile, makeRoom } from './fixtures/room';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';
import { areaResponse } from './fixtures/areas';

const snapshotKey = 'pocket-home.snapshot';

describe('shared room refresh', () => {
  it('reloads wallet and themes for the current room using its id filter', async () => {
    const room = makeRoom();
    useSession.setState({ room });
    const updated = { ...room, coins: 40, wall_key: 'wall_mint' };
    const calls = mockHttp(() => jsonResponse(updated));
    await refreshRoom(room.id);
    expect(useSession.getState().room).toEqual(updated);
    expect(calls[0].url.searchParams.get('id')).toBe(`eq.${room.id}`);
  });

  it('retains the current room when the refresh is refused', async () => {
    const room = makeRoom();
    useSession.setState({ room });
    mockHttp(() => apiError());
    await refreshRoom(room.id);
    expect(useSession.getState().room).toEqual(room);
  });

  it.each([null, makeRoom({ id: 'another-room' })])(
    'ignores a delayed response after leaving the requested room: %j',
    async (nextRoom) => {
      const room = makeRoom();
      useSession.setState({ room });
      const pending = deferred<Response>();
      mockHttp(() => pending.promise);
      const refresh = refreshRoom(room.id);
      useSession.setState({ room: nextRoom });
      pending.resolve(jsonResponse({ ...room, coins: 999 }));
      await refresh;
      expect(useSession.getState().room).toEqual(nextRoom);
    },
  );
});

beforeEach(async () => {
  await clear();
  vi.stubGlobal('navigator', { onLine: true });
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({
    data: { session: makeAuthSession() },
    error: null,
  });
});
afterEach(async () => {
  await clear();
});

describe('session loading and recovery', () => {
  it('opens a matching saved copy with a cached auth session while offline without starting live reads', async () => {
    vi.stubGlobal('navigator', { onLine: false });
    const snap = makeSnapshot();
    await set(snapshotKey, snap);
    await useSession.getState().refresh();
    expect(useSession.getState()).toMatchObject({
      status: 'ready',
      fromSnapshot: true,
      profile: snap.profile,
    });
    expect(fetch).not.toHaveBeenCalled();
  });
  it('does not open another account saved copy when a cached session is offline', async () => {
    vi.stubGlobal('navigator', { onLine: false });
    await set(snapshotKey, makeSnapshot({ profile: makeProfile({ id: 'other-account' }) }));
    await useSession.getState().refresh();
    expect(useSession.getState()).toMatchObject({ status: 'error', fromSnapshot: false });
    expect(fetch).not.toHaveBeenCalled();
  });
  it('loads the profile, shared room and both members', async () => {
    const profile = makeProfile();
    const partner = makeProfile({ id: 'partner', display_name: 'Bo' });
    const room = makeRoom();
    const calls = mockHttp(({ url }) => {
      const area = areaResponse(url);
      if (area) return area;
      if (url.pathname.endsWith('/profiles')) {
        return jsonResponse(
          url.searchParams.get('id')?.startsWith('eq.') ? profile : [profile, partner],
        );
      }
      if (url.pathname.endsWith('/room_members')) {
        return jsonResponse(
          url.searchParams.has('user_id')
            ? [{ room_id: room.id }]
            : [{ user_id: profile.id }, { user_id: partner.id }],
        );
      }
      if (url.pathname.endsWith('/rooms')) return jsonResponse(room);
      throw new Error(`Unexpected request: ${url}`);
    });
    await useSession.getState().refresh();
    expect(useSession.getState()).toMatchObject({
      status: 'ready',
      profile,
      room,
      members: [profile, partner],
      fromSnapshot: false,
      authMessage: null,
    });
    expect(calls.find((c) => c.url.pathname.endsWith('/rooms'))?.url.searchParams.get('id')).toBe(
      `eq.${room.id}`,
    );
  });

  it('shows pairing only after a successful membership query returns no room', async () => {
    mockHttp(({ url }) => jsonResponse(url.pathname.endsWith('/profiles') ? makeProfile() : []));
    await useSession.getState().refresh();
    expect(useSession.getState()).toMatchObject({
      status: 'noRoom',
      room: null,
      members: [],
      profile: makeProfile(),
    });
  });

  it('clears session identity when there is no authenticated user', async () => {
    useSession.setState({
      status: 'ready',
      profile: makeProfile(),
      room: makeRoom(),
      members: [makeProfile()],
    });
    vi.mocked(supabase.auth.getSession).mockResolvedValue({ data: { session: null }, error: null });
    await useSession.getState().refresh();
    expect(useSession.getState()).toMatchObject({
      status: 'signedOut',
      session: null,
      profile: null,
      room: null,
      members: [],
    });
    expect(fetch).not.toHaveBeenCalled();
  });

  it('opens the saved copy without a readable session while offline', async () => {
    const snap = makeSnapshot();
    await set(snapshotKey, snap);
    vi.stubGlobal('navigator', { onLine: false });
    vi.mocked(supabase.auth.getSession).mockRejectedValue(new Error('offline'));
    await useSession.getState().refresh();
    expect(useSession.getState()).toMatchObject({
      status: 'ready',
      profile: snap.profile,
      room: snap.room,
      fromSnapshot: true,
    });
    expect(fetch).not.toHaveBeenCalled();
  });

  it('falls back to the current user’s saved room when live loading fails', async () => {
    const snap = makeSnapshot();
    await set(snapshotKey, snap);
    mockHttp(() => apiError());
    await useSession.getState().refresh();
    expect(useSession.getState()).toMatchObject({
      status: 'ready',
      profile: snap.profile,
      fromSnapshot: true,
    });
  });

  it('does not restore another account’s snapshot on a live-load failure', async () => {
    await set(snapshotKey, makeSnapshot({ profile: makeProfile({ id: 'another-account' }) }));
    mockHttp(() => apiError());
    await useSession.getState().refresh();
    expect(useSession.getState().profile).toBeNull();
    expect(useSession.getState().fromSnapshot).toBe(false);
    expect(useSession.getState().authMessage).toContain("Couldn't load your room");
  });

  // REG-001 (fixed): see docs/TESTING_DEFECTS.md.
  it('[REG-001] leaves the loading state when the first room fetch fails without a snapshot', async () => {
    useSession.setState({ status: 'loading', authMessage: null });
    mockHttp(() => apiError());
    await useSession.getState().refresh();
    expect(useSession.getState().status).toBe('error');
    expect(useSession.getState().authMessage).toContain("Couldn't load your room");
  });

  it('[REG-001] retrying from the error state shows loading, then the room once it loads', async () => {
    useSession.setState({ status: 'error', authMessage: 'Could not load' });
    const profile = makeProfile();
    const room = makeRoom();
    mockHttp(({ url }) => {
      const area = areaResponse(url);
      if (area) return area;
      if (url.pathname.endsWith('/profiles')) {
        return jsonResponse(url.searchParams.get('id')?.startsWith('eq.') ? profile : [profile]);
      }
      if (url.pathname.endsWith('/room_members')) {
        return jsonResponse(
          url.searchParams.has('user_id') ? [{ room_id: room.id }] : [{ user_id: profile.id }],
        );
      }
      if (url.pathname.endsWith('/rooms')) return jsonResponse(room);
      throw new Error(`Unexpected request: ${url}`);
    });
    retryLoad();
    expect(useSession.getState()).toMatchObject({ status: 'loading', authMessage: null });
    await vi.waitFor(() => expect(useSession.getState().status).toBe('ready'));
  });

  it('signs out and removes the saved snapshot', async () => {
    await set(snapshotKey, makeSnapshot());
    vi.spyOn(supabase.auth, 'signOut').mockResolvedValue({ error: null });
    vi.mocked(supabase.auth.getSession).mockResolvedValue({ data: { session: null }, error: null });
    await useSession.getState().signOut();
    expect(supabase.auth.signOut).toHaveBeenCalledOnce();
    expect(useSession.getState().status).toBe('signedOut');
    await vi.waitFor(async () => expect(await loadSnapshot()).toBeNull());
  });

  it('only shows signed out once the login and the saved copy are gone', async () => {
    await set(snapshotKey, makeSnapshot());
    const loggedOut = deferred<{ error: null }>();
    vi.spyOn(supabase.auth, 'signOut').mockReturnValue(loggedOut.promise);
    vi.mocked(supabase.auth, true).getSession.mockResolvedValue({
      data: { session: null },
      error: null,
    });
    const done = useSession.getState().signOut();
    // The login is still being removed: nothing may claim signed out yet, and no person's data remains.
    await vi.waitFor(() => expect(supabase.auth.signOut).toHaveBeenCalledOnce());
    expect(useSession.getState().status).toBe('loading');
    expect(useSession.getState()).toMatchObject({ profile: null, room: null, members: [] });
    expect(await loadSnapshot()).toBeNull();
    loggedOut.resolve({ error: null });
    await done;
    expect(useSession.getState().status).toBe('signedOut');
  });
});
