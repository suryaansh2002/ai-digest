import type { Item } from '../../src/data/items';
import type { FurnitureSnapshot } from '../../src/data/offline';
import type { Egg, Pet } from '../../src/data/pets';
import type { QuestPost } from '../../src/data/quests';
import { makeProfile, makeRoom } from './room';
import { areaFixture, livingId } from './areas';

export function makeItem(overrides: Partial<Item> = {}): Item {
  return {
    id: 'item-1',
    room_id: makeRoom().id,
    item_key: 'stool',
    is_placed: true,
    tile_x: 2,
    tile_y: 4,
    flipped: false,
    area_id: overrides.is_placed === false ? null : livingId,
    ...overrides,
  };
}

export function makePet(overrides: Partial<Pet> = {}): Pet {
  return {
    id: 'pet-1',
    room_id: makeRoom().id,
    species_key: 'dog',
    name: 'Biscuit',
    fullness: 100,
    last_fed_at: '2026-10-31T00:00:00Z',
    created_at: '2026-10-31T00:00:00Z',
    ...overrides,
  };
}

export function makeEgg(overrides: Partial<Egg> = {}): Egg {
  return {
    id: 'egg-1',
    room_id: makeRoom().id,
    egg_key: 'egg_basic',
    hatches_at: '2026-10-31T00:30:00Z',
    hatched: false,
    created_at: '2026-10-31T00:00:00Z',
    ...overrides,
  };
}

export function makePost(overrides: Partial<QuestPost> = {}): QuestPost {
  return {
    id: 'post-1',
    room_id: makeRoom().id,
    user_id: makeProfile().id,
    quest_date: '2026-10-31',
    prompt_key: 'free',
    photo_path: 'room/user/photo.jpg',
    thumb_path: 'room/user/photo-thumb.jpg',
    feed_path: 'room/user/photo-feed.jpg',
    caption: null,
    created_at: '2026-10-31T00:00:00Z',
    ...overrides,
  };
}

export function makeSnapshot(overrides: Partial<FurnitureSnapshot> = {}): FurnitureSnapshot {
  const profile = makeProfile();
  return {
    v: 3,
    savedAt: Date.parse('2026-10-31T00:00:00Z'),
    profile,
    room: makeRoom(),
    members: [profile],
    items: [makeItem({ rotation: 0, placement_version: 0 })],
    pets: [makePet()],
    eggs: [makeEgg()],
    posts: [makePost()],
    reactions: [],
    areaContext: areaFixture(),
    ...overrides,
  };
}
