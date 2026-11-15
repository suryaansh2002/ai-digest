import { get, set } from 'idb-keyval';
import { useItems, type Item } from './items';
import { usePets, type Egg, type Pet } from './pets';
import { useQuests, type QuestPost, type Reaction } from './quests';
import { useSession } from './session';
import { clearAreas, useAreas, validAreaContext } from './areas';
import type { Area, AreaTemplate, HouseRule, HouseType, Profile, Room } from './types';
import { furnitureContract, validItemPose } from './furnitureContract';
import { areaStyleContract } from './areaThemeContract';
import { objectContract, validObjectState } from './objectContract';

type SharedSnapshot = {
  savedAt: number;
  profile: Profile;
  members: Profile[];
  pets: Pet[];
  eggs: Egg[];
  posts: QuestPost[];
  reactions: Reaction[];
};
export type LegacySnapshot = SharedSnapshot & {
  v: 1;
  room: Omit<Room, 'house_type_key' | 'house_type_version' | 'area_expansion_enabled'>;
  items: Omit<Item, 'area_id'>[];
};
export type Snapshot = SharedSnapshot & {
  v: 4;
  room: Room;
  items: Item[];
  areaContext: {
    areas: Area[];
    templates: AreaTemplate[];
    rules: HouseRule[];
    policy: HouseType;
    activeAreaId: string;
    complete: boolean;
  };
};
export type AreaSnapshot = Omit<Snapshot, 'v'> & { v: 2 };
export type FurnitureSnapshot = Omit<Snapshot, 'v'> & { v: 3 };
export type ObjectSnapshot = Omit<Snapshot, 'v'> & { v: 5 };
export type SavedSnapshot =
  ObjectSnapshot | Snapshot | FurnitureSnapshot | AreaSnapshot | LegacySnapshot;
const KEY = 'pocket-home.snapshot';
let writes = Promise.resolve();
let generation = 0;

export function buildSnapshot(): ObjectSnapshot | Snapshot | FurnitureSnapshot | null {
  const s = useSession.getState(),
    a = useAreas.getState();
  if (
    s.status !== 'ready' ||
    s.fromSnapshot ||
    !s.profile ||
    !s.room ||
    a.status !== 'ready' ||
    !a.complete ||
    !a.policy ||
    !a.activeAreaId ||
    !a.areas.some((area) => area.id === a.activeAreaId) ||
    a.houseId !== s.room.id ||
    a.userId !== s.profile.id ||
    !useItems.getState().loaded ||
    !usePets.getState().loaded ||
    !useQuests.getState().loaded
  )
    return null;
  const modern = furnitureContract(s.room) === 'modern';
  const objects = objectContract(s.room);
  if (
    furnitureContract(s.room) === 'invalid' ||
    objects === 'invalid' ||
    useItems.getState().error ||
    Object.keys(useItems.getState().pending).length ||
    Object.keys(useItems.getState().unconfirmed).length ||
    useItems
      .getState()
      .items.some(
        (item) => !validItemPose(item, modern) || !validObjectState(item, objects === 'modern'),
      )
  )
    return null;
  // Never replace a good cache with partial/malformed modern styles. An explicitly
  // old server still writes v3; do not invent server capabilities or revisions.
  const styles = a.areas.map((area) => areaStyleContract(s.room, area));
  if (styles.some((style) => style.status === 'invalid')) return null;
  const styled = Object.hasOwn(s.room, 'area_theme_contract_version');
  if (objects === 'modern' && (!styled || !modern)) return null;
  return {
    v: objects === 'modern' ? 5 : styled ? 4 : 3,
    savedAt: Date.now(),
    profile: s.profile,
    room: s.room,
    members: s.members,
    items: useItems.getState().items.map((item) => ({
      ...item,
      rotation: item.rotation ?? 0,
      placement_version: item.placement_version ?? 0,
    })),
    pets: usePets.getState().pets,
    eggs: usePets.getState().eggs,
    posts: useQuests.getState().posts,
    reactions: useQuests.getState().reactions,
    areaContext: {
      areas: a.areas,
      templates: a.templates,
      rules: a.rules,
      policy: a.policy,
      activeAreaId: a.activeAreaId,
      complete: true,
    },
  };
}

export async function saveSnapshot() {
  const snap = buildSnapshot();
  if (!snap) return;
  const revision = generation;
  writes = writes
    .catch(() => undefined)
    .then(async () => {
      if (revision === generation && useSession.getState().profile?.id === snap.profile.id)
        await set(KEY, snap);
    });
  try {
    await writes;
  } catch {
    /* storage unavailable */
  }
}

function isSaved(value: unknown): value is SavedSnapshot {
  if (!value || typeof value !== 'object') return false;
  const s = value as SavedSnapshot;
  if (
    (s.v !== 1 && s.v !== 2 && s.v !== 3 && s.v !== 4 && s.v !== 5) ||
    !s.profile?.id ||
    !s.room?.id ||
    !Array.isArray(s.members) ||
    !Array.isArray(s.items) ||
    !Array.isArray(s.pets) ||
    !Array.isArray(s.eggs) ||
    !Array.isArray(s.posts) ||
    !Array.isArray(s.reactions)
  )
    return false;
  if ([...s.items, ...s.pets, ...s.eggs, ...s.posts].some((row) => row.room_id !== s.room.id))
    return false;
  if (
    furnitureContract(s.room as Room) === 'invalid' ||
    objectContract(s.room as Room) === 'invalid' ||
    (s.v === 5 &&
      (objectContract(s.room) !== 'modern' || furnitureContract(s.room) !== 'modern')) ||
    s.items.some(
      (item) =>
        !validItemPose(item as Item, s.v >= 3 || furnitureContract(s.room as Room) === 'modern') ||
        !validObjectState(item as Item, s.v === 5),
    )
  )
    return false;
  // Old v1 writers can receive modern room fields via select('*'), but have no
  // area rows. Their living-room projection remains the only available style.
  if (s.v === 1)
    return (
      (!Object.hasOwn(s.room, 'area_theme_contract_version') ||
        s.room.area_theme_contract_version === 1) &&
      typeof s.room.wall_key === 'string' &&
      !!s.room.wall_key &&
      typeof s.room.floor_key === 'string' &&
      !!s.room.floor_key
    );
  const a = s.areaContext;
  if (
    !a ||
    !Array.isArray(a.areas) ||
    !Array.isArray(a.templates) ||
    !Array.isArray(a.rules) ||
    !a.policy ||
    typeof a.complete !== 'boolean' ||
    !validAreaContext(a.areas, a.policy, a.rules, s.room) ||
    a.areas.some((area) => areaStyleContract(s.room, area).status === 'invalid') ||
    (s.v >= 4 && (!a.complete || s.room.area_theme_contract_version !== 1))
  )
    return false;
  return (
    a.areas.some((area) => area.id === a.activeAreaId) &&
    s.items.every((item) =>
      item.is_placed ? a.areas.some((area) => area.id === item.area_id) : item.area_id === null,
    )
  );
}

export async function loadSnapshot(): Promise<SavedSnapshot | null> {
  try {
    await writes.catch(() => undefined);
    const value: unknown = await get(KEY);
    return isSaved(value) ? value : null;
  } catch {
    return null;
  }
}

/** A v1 copy has no area UUIDs. Its legacy view is explicitly read-only. */
export function hydrate(snap: SavedSnapshot) {
  if (!isSaved(snap)) throw new Error('Invalid saved furniture. Reconnect to load this house.');
  clearAreas();
  if (snap.v !== 1) {
    const a = snap.areaContext;
    const livingAreaId = a.areas.find(
      (area) => area.template_key === 'living_room' && area.starter_slot === 1,
    )!.id;
    useAreas.setState({
      ...a,
      houseId: snap.room.id,
      userId: snap.profile.id,
      status: 'ready',
      activeAreaId: snap.room.area_expansion_enabled ? a.activeAreaId : livingAreaId,
      livingAreaId,
      scopeId: crypto.randomUUID(),
      expansionEnabled: snap.room.area_expansion_enabled,
      viewEpoch: crypto.randomUUID(),
    });
  } else {
    useAreas.setState({
      houseId: snap.room.id,
      userId: snap.profile.id,
      status: 'legacy',
      complete: false,
      scopeId: crypto.randomUUID(),
      viewEpoch: 'legacy',
    });
  }
  const room: Room =
    snap.v !== 1
      ? { ...snap.room }
      : {
          ...snap.room,
          house_type_key: '',
          house_type_version: 0,
          area_expansion_enabled: false,
        };
  // Hydration only: leave the original IndexedDB value untouched. A v1 copy has
  // no independent styles to resolve, even when its old writer saw a modern DB.
  if (snap.v === 1) {
    delete room.area_theme_contract_version;
  }
  // Older writers did not promise a complete object-state contract. Preserve
  // their layout without inventing confirmed OFF or allowing object writes.
  if (snap.v < 5) delete room.object_contract_version;
  const items: Item[] = snap.items.map((item) => ({
    ...item,
    area_id: snap.v === 1 ? null : (item as Item).area_id,
    rotation: item.rotation ?? 0,
    placement_version: item.placement_version ?? 0,
  }));
  if (snap.v < 5)
    for (const item of items) {
      delete item.is_on;
      delete item.media_key;
      delete item.state_version;
    }
  useItems.setState({
    items,
    loaded: true,
    pending: {},
    unconfirmed: {},
    error: null,
    saveError: null,
  });
  usePets.setState({ pets: snap.pets, eggs: snap.eggs, loaded: true });
  useQuests.setState({ posts: snap.posts, reactions: snap.reactions, loaded: true });
  useSession.setState({
    status: 'ready',
    profile: snap.profile,
    room,
    members: snap.members,
    fromSnapshot: true,
    authMessage: null,
  });
}

let started = false;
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
  for (const store of [useSession, useAreas, useItems, usePets, useQuests]) store.subscribe(queue);
}

export async function clearSnapshot() {
  generation++;
  writes = writes.catch(() => undefined).then(() => set(KEY, undefined));
  try {
    await writes;
  } catch {
    /* storage unavailable */
  }
}
