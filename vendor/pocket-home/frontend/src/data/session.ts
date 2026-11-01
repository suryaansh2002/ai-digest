import { create } from 'zustand';
import type { Session } from '@supabase/supabase-js';
import { supabase } from './supabase';
import type { Profile, Room } from './types';

type Status = 'loading' | 'signedOut' | 'noRoom' | 'ready' | 'error';

type SessionState = {
  status: Status;
  session: Session | null;
  profile: Profile | null;
  room: Room | null;
  members: Profile[];
  authMessage: string | null;
  /** True while showing the saved offline copy instead of live data. */
  fromSnapshot: boolean;
  refresh: () => Promise<void>;
  signOut: () => Promise<void>;
};

/** Loads who I am, which room I'm in, and who shares it. React reads this; Phaser never fetches. */
async function loadAll(session: Session) {
  // supabase-js reports network failures as `error` instead of throwing, so check them: a failed
  // request must never be mistaken for "you have no room".
  const must = <T>(r: { data: T; error: unknown }) => {
    if (r.error) throw r.error;
    return r.data;
  };
  const [profile, membership] = await Promise.all([
    supabase.from('profiles').select('*').eq('id', session.user.id).single().then(must),
    supabase.from('room_members').select('room_id').eq('user_id', session.user.id).maybeSingle().then(must),
  ]);
  if (!membership) return { profile: profile as Profile, room: null, members: [] as Profile[] };
  const [room, memberRows] = await Promise.all([
    supabase.from('rooms').select('*').eq('id', membership.room_id).single().then(must),
    supabase.from('room_members').select('user_id').eq('room_id', membership.room_id).then(must),
  ]);
  const ids = (memberRows ?? []).map((m) => m.user_id);
  const members = must(await supabase.from('profiles').select('*').in('id', ids));
  return { profile: profile as Profile, room: room as Room, members: (members ?? []) as Profile[] };
}

export const useSession = create<SessionState>((set, get) => ({
  status: 'loading',
  session: null,
  profile: null,
  room: null,
  members: [],
  authMessage: null,
  fromSnapshot: false,
  async refresh() {
    const offline = await import('./offline');
    const session: Session | null = await supabase.auth
      .getSession()
      .then((r) => r.data.session)
      .catch(() => null);
    if (!session) {
      // No signal and no readable session: open from the saved copy if we have one.
      const snap = !navigator.onLine ? await offline.loadSnapshot() : null;
      if (snap) {
        offline.hydrate(snap);
        return;
      }
      set({ status: 'signedOut', session: null, profile: null, room: null, members: [], fromSnapshot: false });
      return;
    }
    try {
      const all = await loadAll(session);
      set({ ...all, session, status: all.room ? 'ready' : 'noRoom', fromSnapshot: false, authMessage: null });
    } catch {
      const snap = await offline.loadSnapshot();
      if (snap && snap.profile.id === session.user.id) {
        set({ session });
        offline.hydrate(snap);
      } else {
        // Signed in, but no live data and no saved copy to fall back on: show a retry screen instead
        // of leaving the app on "Loading..." forever. Foregrounding or coming back online retries too.
        set({ session, status: 'error', authMessage: "Couldn't load your room. Check your connection and try again." });
      }
    }
  },
  async signOut() {
    await supabase.auth.signOut();
    (await import('./offline')).clearSnapshot().catch(() => undefined); // don't leave one person's data for the next
    await get().refresh();
  },
}));

/** "Try again" on the load-error screen: show the loading state again, then reload. */
export function retryLoad() {
  useSession.setState({ status: 'loading', authMessage: null });
  void useSession.getState().refresh();
}

/** Refresh shared room fields without reloading identity or restoring a previous room. */
export async function refreshRoom(roomId: string) {
  const { data, error } = await supabase.from('rooms').select('*').eq('id', roomId).single();
  if (!error && data && useSession.getState().room?.id === roomId) {
    useSession.setState({ room: data as Room });
  }
}

let started = false;
/** Call once at startup: loads state, then reacts to sign-in/out and expired sessions. */
export function startSession() {
  if (started) return;
  started = true;
  const { refresh } = useSession.getState();
  void refresh();
  void import('./offline').then((m) => m.startSnapshotting());
  // Back online after being offline: replace the saved copy with live data.
  window.addEventListener('online', () => void useSession.getState().refresh());
  supabase.auth.onAuthStateChange((event) => {
    if (event === 'SIGNED_OUT') {
      useSession.setState({ authMessage: 'You were signed out. Please sign in again.' });
    }
    if (event === 'SIGNED_IN' || event === 'SIGNED_OUT' || event === 'USER_UPDATED') void refresh();
  });
  // iOS suspends the app in the background: re-check when it comes back.
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') void refresh();
  });
}
