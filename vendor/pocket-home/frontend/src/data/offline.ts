import { get, set } from 'idb-keyval';
import { useItems, type Item } from './items';
import { usePets, type Egg, type Pet } from './pets';
import { useQuests, type QuestPost, type Reaction } from './quests';
import { useSession } from './session';
import type { Profile, Room } from './types';

// A small copy of the last room state, so the app can open without signal and show what it knew.
// Photos are not cached. Anything important lives in Supabase; this is only a convenience.
export type Snapshot = {
  v: 1;
  savedAt: number;
  profile: Profile;
  room: Room;
  members: Profile[];
  items: Item[];
  pets: Pet[];
  eggs: Egg[];
  posts: QuestPost[];
  reactions: Reaction[];
};
const KEY = 'pocket-home.snapshot';

export function buildSnapshot(): Snapshot | null {
  const s = useSession.getState();
  if (s.status !== 'ready' || !s.profile || !s.room) return null;
  return {
    v: 1,
    savedAt: Date.now(),
    profile: s.profile,
    room: s.room,
    members: s.members,
    items: useItems.getState().items,
    pets: usePets.getState().pets,
    eggs: usePets.getState().eggs,
    posts: useQuests.getState().posts,
    reactions: useQuests.getState().reactions,
  };
}

export async function saveSnapshot() {
  const snap = buildSnapshot();
  if (!snap) return;
  try {
    await set(KEY, snap);
  } catch {
    /* storage unavailable */
  }
}

export async function loadSnapshot(): Promise<Snapshot | null> {
  try {
    const snap = (await get(KEY)) as Snapshot | undefined;
    return snap && snap.v === 1 ? snap : null;
  } catch {
    return null;
  }
}

/** Puts a snapshot into the stores (read-only view while offline). */
export function hydrate(snap: Snapshot) {
  useItems.setState({ items: snap.items, loaded: true });
  usePets.setState({ pets: snap.pets, eggs: snap.eggs, loaded: true });
  useQuests.setState({ posts: snap.posts, reactions: snap.reactions, loaded: true });
  useSession.setState({ status: 'ready', profile: snap.profile, room: snap.room, members: snap.members, fromSnapshot: true, authMessage: null });
}

let started = false;
/** Saves a fresh snapshot (debounced) whenever the live data changes. */
export function startSnapshotting() {
  if (started) return;
  started = true;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const queue = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (!useSession.getState().fromSnapshot && navigator.onLine) void saveSnapshot();
    }, 1500);
  };
  for (const store of [useSession, useItems, usePets, useQuests]) store.subscribe(queue);
}

export async function clearSnapshot() {
  try {
    await set(KEY, undefined);
  } catch {
    /* ignore */
  }
}
