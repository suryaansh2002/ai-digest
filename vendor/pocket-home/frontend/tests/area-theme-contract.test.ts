import { describe, expect, it } from 'vitest';
import {
  areaStyleContract,
  createAreaStyleDraft,
  styleDraftMatches,
  validThemeRevision,
} from '../src/data/areaThemeContract';
import { makeRoom } from './fixtures/room';
import { makeArea } from './fixtures/areas';
import type { Area, Room } from '../src/data/types';

const house = () => makeRoom({ area_theme_contract_version: 1 });
const scope = (userId = 'user-a') => ({
  userId,
  scopeId: 'session-scope',
  viewEpoch: 'room-visit',
});
const kitchen = (room = house()) =>
  makeArea({
    room_id: room.id,
    template_key: 'kitchen',
    wall_key: 'wall_default',
    floor_key: 'floor_default',
    theme_revision: 0,
  });

describe('area appearance compatibility boundary', () => {
  it('accepts current-main wooden flooring as a private area style without mutating the room', () => {
    const room = house();
    const area = kitchen(room);
    const draft = createAreaStyleDraft(scope(), room, area, {
      wall_key: 'wall_mint',
      floor_key: 'floor_wood',
    });
    expect(draft).toMatchObject({ areaId: area.id, floor_key: 'floor_wood', baseRevision: 0 });
    expect(area.floor_key).toBe('floor_default');
    expect(room.floor_key).toBe('floor_default');
  });

  it('preserves legacy living themes and historical defaults elsewhere', () => {
    const room = makeRoom({ wall_key: 'wall_yellow', floor_key: 'floor_brick' });
    const living = makeArea({ room_id: room.id, template_key: 'living_room', starter_slot: 1 });
    expect(areaStyleContract(room, living)).toEqual({
      status: 'legacy',
      style: { wall_key: 'wall_yellow', floor_key: 'floor_brick' },
    });
    expect(areaStyleContract(room, { ...living, template_key: 'bedroom' })).toEqual({
      status: 'legacy',
      style: { wall_key: 'wall_default', floor_key: 'floor_default' },
    });
  });

  it('reads native area fields and preserves unknown future style keys', () => {
    const room = house();
    const area = { ...kitchen(room), wall_key: 'wall_future' };
    expect(areaStyleContract(room, area)).toEqual({
      status: 'modern',
      style: { wall_key: 'wall_future', floor_key: 'floor_default', theme_revision: 0 },
    });
    expect(area.wall_key).toBe('wall_future');
  });

  it('rejects foreign areas and missing context', () => {
    expect(areaStyleContract(house(), { ...kitchen(), room_id: 'other-house' }).status).toBe(
      'invalid',
    );
    expect(areaStyleContract(null, kitchen()).status).toBe('invalid');
    expect(areaStyleContract(house(), null).status).toBe('invalid');
  });

  it.each([undefined, null, 0, 2, '1'])(
    'does not mistake an unsupported/partial contract %s for legacy',
    (version) => {
      const room = { ...house(), area_theme_contract_version: version } as unknown as Room;
      expect(areaStyleContract(room, kitchen(room)).status).toBe('invalid');
    },
  );

  it.each(['wall_key', 'floor_key', 'theme_revision'] as const)(
    'requires modern field %s and rejects partial legacy data',
    (field) => {
      const room = house();
      const area: Area = kitchen(room);
      delete area[field];
      expect(areaStyleContract(room, area).status).toBe('invalid');
      expect(areaStyleContract(makeRoom(), kitchen()).status).toBe('invalid');
    },
  );

  it.each([-1, 2147483648, 0.5, NaN, Infinity, '0', null, undefined])(
    'rejects invalid revision %s',
    (revision) => {
      expect(validThemeRevision(revision)).toBe(false);
      expect(
        areaStyleContract(house(), { ...kitchen(), theme_revision: revision } as Area).status,
      ).toBe('invalid');
    },
  );

  it('accepts both revision boundaries and rejects missing style keys', () => {
    expect(validThemeRevision(0)).toBe(true);
    expect(validThemeRevision(2147483647)).toBe(true);
    expect(areaStyleContract(house(), { ...kitchen(), floor_key: '' }).status).toBe('invalid');
  });
});

describe('temporary style draft contract', () => {
  it('captures a frozen intent without mutating confirmed room data', () => {
    const room = house();
    const area = kitchen(room);
    const before = { ...area };
    const draft = createAreaStyleDraft(scope(), room, area, {
      wall_key: 'wall_mint',
      floor_key: 'floor_grey',
    })!;
    expect(draft).toEqual({
      userId: 'user-a',
      scopeId: 'session-scope',
      viewEpoch: 'room-visit',
      houseId: room.id,
      areaId: area.id,
      baseRevision: 0,
      wall_key: 'wall_mint',
      floor_key: 'floor_grey',
    });
    expect(Object.isFrozen(draft)).toBe(true);
    expect(area).toEqual(before);
    expect(styleDraftMatches(draft, scope(), room, area)).toBe(true);
    expect(styleDraftMatches(draft, scope('user-b'), room, area)).toBe(false);
    expect(styleDraftMatches(draft, { ...scope(), scopeId: 'signed-in-again' }, room, area)).toBe(
      false,
    );
    expect(
      styleDraftMatches(draft, { ...scope(), viewEpoch: 'returned-to-same-room' }, room, area),
    ).toBe(false);
    expect(styleDraftMatches(draft, scope(), { ...room, id: 'another-house' }, area)).toBe(false);
    expect(styleDraftMatches(draft, scope(), room, { ...area, id: 'another-area' })).toBe(false);
    expect(styleDraftMatches(draft, scope(), room, { ...area, theme_revision: 1 })).toBe(false);
  });

  it.each(['wall_future', 'stool', 'floor_grey', 'constructor', '__proto__'])(
    'refuses invalid or unsupported draft wall %s',
    (wall_key) => {
      expect(
        createAreaStyleDraft(scope(), house(), kitchen(), { wall_key, floor_key: 'floor_default' }),
      ).toBeNull();
    },
  );

  it('does not create a writable preview from an unsupported house or anonymous scope', () => {
    const desired = { wall_key: 'wall_default', floor_key: 'floor_default' };
    expect(createAreaStyleDraft(scope(''), house(), kitchen(), desired)).toBeNull();
    expect(
      createAreaStyleDraft({ ...scope(), scopeId: '' }, house(), kitchen(), desired),
    ).toBeNull();
    expect(
      createAreaStyleDraft({ ...scope(), viewEpoch: '' }, house(), kitchen(), desired),
    ).toBeNull();
    expect(createAreaStyleDraft(scope(), makeRoom(), makeArea(), desired)).toBeNull();
    expect(
      createAreaStyleDraft(scope(), house(), kitchen(), { ...desired, floor_key: 'wall_mint' }),
    ).toBeNull();
  });
});
