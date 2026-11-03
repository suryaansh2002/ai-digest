import type { Profile, Room } from '../../src/data/types';

export function makeProfile(overrides: Partial<Profile> = {}): Profile {
  return {
    id: '00000000-0000-4000-8000-000000000001',
    display_name: 'Ada',
    character_key: 'char_01',
    accent_color: '#E8527A',
    ...overrides,
  };
}

export function makeRoom(overrides: Partial<Room> = {}): Room {
  return {
    id: '00000000-0000-4000-8000-000000000002',
    name: 'Nook',
    invite_code: 'ABC123',
    timezone: 'Asia/Singapore',
    wall_key: 'wall_default',
    floor_key: 'floor_default',
    coins: 200,
    streak_count: 0,
    best_streak: 0,
    last_streak_date: null,
    house_type_key: 'starter_cottage',
    house_type_version: 1,
    area_expansion_enabled: true,
    ...overrides,
  };
}
