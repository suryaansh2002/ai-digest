import { expect, it } from 'vitest';
import { acceptsAreaMove } from '../src/game/areaPresence';
const context = {
  partner: {
    user_id: 'partner',
    display_name: 'Partner',
    character_key: 'char_01',
    accent_color: '#ffffff',
    area_id: 'living',
    view_epoch: 'visit-2',
  },
  activeAreaId: 'living',
  livingAreaId: 'living',
  expansionEnabled: true,
  lastTimestamp: 100,
};
const packet = {
  user_id: 'partner',
  area_id: 'living',
  view_epoch: 'visit-2',
  x: 80,
  y: 100,
  dir: 'down',
  anim: 'idle',
  t: 101,
};
it('accepts the partner movement from the current room visit', () =>
  expect(acceptsAreaMove(packet, context)).toBe(true));
it.each([
  { ...packet, area_id: 'bedroom' },
  { ...packet, view_epoch: 'visit-1', t: 1000 },
  { ...packet, user_id: 'outsider' },
  { ...packet, t: 99 },
  { ...packet, x: NaN },
  null,
])('drops stale, foreign and malformed movement (%j)', (value) =>
  expect(acceptsAreaMove(value, context)).toBe(false),
);
it('accepts legacy movement only in the supported living-only window', () => {
  const legacy = { ...packet, area_id: undefined, view_epoch: undefined };
  const before = {
    ...context,
    expansionEnabled: false,
    partner: { ...context.partner, view_epoch: undefined },
  };
  expect(acceptsAreaMove(legacy, before)).toBe(true);
  expect(acceptsAreaMove(legacy, { ...before, expansionEnabled: true })).toBe(false);
});
