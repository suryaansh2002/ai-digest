import { CATALOG_BY_KEY } from '../game/catalog';
import type { Area, Room } from './types';

export type AreaStyle = { wall_key: string; floor_key: string };
export type ConfirmedAreaStyle = AreaStyle & { theme_revision: number };
export type AreaStyleResult =
  | { status: 'legacy'; style: AreaStyle }
  | { status: 'modern'; style: ConfirmedAreaStyle }
  | { status: 'invalid' };

const fields = ['wall_key', 'floor_key', 'theme_revision'] as const;
const key = (value: unknown): value is string => typeof value === 'string' && value.length > 0;
export const validThemeRevision = (value: unknown): value is number =>
  Number.isInteger(value) && (value as number) >= 0 && (value as number) <= 2147483647;

/** Shape only: unknown future catalogue keys stay intact and never become URLs. */
export function areaStyleContract(room: Room | null, area: Area | null): AreaStyleResult {
  if (!room || !area || !key(room.id) || !key(area.id) || area.room_id !== room.id)
    return { status: 'invalid' };
  const hasContract = Object.hasOwn(room, 'area_theme_contract_version');
  if (!hasContract) {
    if (fields.some((field) => Object.hasOwn(area, field))) return { status: 'invalid' };
    const living = area.template_key === 'living_room' && area.starter_slot === 1;
    if (living && (!key(room.wall_key) || !key(room.floor_key))) return { status: 'invalid' };
    return {
      status: 'legacy',
      style: living
        ? { wall_key: room.wall_key, floor_key: room.floor_key }
        : { wall_key: 'wall_default', floor_key: 'floor_default' },
    };
  }
  if (
    room.area_theme_contract_version !== 1 ||
    !fields.every((field) => Object.hasOwn(area, field)) ||
    !key(area.wall_key) ||
    !key(area.floor_key) ||
    !validThemeRevision(area.theme_revision)
  )
    return { status: 'invalid' };
  return {
    status: 'modern',
    style: {
      wall_key: area.wall_key,
      floor_key: area.floor_key,
      theme_revision: area.theme_revision,
    },
  };
}

/** Later preview UI owns this ephemeral value; it is never an area row/snapshot. */
export type StyleScope = { userId: string; scopeId: string; viewEpoch: string };
export type AreaStyleDraft = Readonly<
  AreaStyle &
    StyleScope & {
      houseId: string;
      areaId: string;
      baseRevision: number;
    }
>;

export function createAreaStyleDraft(
  scope: StyleScope,
  room: Room,
  area: Area,
  desired: AreaStyle,
): AreaStyleDraft | null {
  const current = areaStyleContract(room, area);
  if (!scope.userId || !scope.scopeId || !scope.viewEpoch || current.status !== 'modern')
    return null;
  for (const [field, kind] of [
    ['wall_key', 'wall'],
    ['floor_key', 'floor'],
  ] as const) {
    const id = desired[field];
    const entry = Object.hasOwn(CATALOG_BY_KEY, id) ? CATALOG_BY_KEY[id] : undefined;
    if (!entry || entry.kind !== kind || entry.price !== 0) return null;
  }
  return Object.freeze({
    userId: scope.userId,
    scopeId: scope.scopeId,
    viewEpoch: scope.viewEpoch,
    houseId: room.id,
    areaId: area.id,
    baseRevision: current.style.theme_revision,
    wall_key: desired.wall_key,
    floor_key: desired.floor_key,
  });
}

export function styleDraftMatches(
  draft: AreaStyleDraft,
  scope: StyleScope,
  room: Room,
  area: Area,
): boolean {
  const current = areaStyleContract(room, area);
  return (
    current.status === 'modern' &&
    draft.userId === scope.userId &&
    draft.scopeId === scope.scopeId &&
    draft.viewEpoch === scope.viewEpoch &&
    draft.houseId === room.id &&
    draft.areaId === area.id &&
    draft.baseRevision === current.style.theme_revision
  );
}

/** Rendering is shared by Room and Shop; malformed modern rows never become legacy. */
export function resolveAreaStyle(room: Room | null, area: Area | null): AreaStyle {
  // Very old servers have no area collection at all.
  if (room && !area && !Object.hasOwn(room, 'area_theme_contract_version'))
    return { wall_key: room.wall_key, floor_key: room.floor_key };
  const confirmed = areaStyleContract(room, area);
  return confirmed.status === 'invalid'
    ? { wall_key: 'wall_default', floor_key: 'floor_default' }
    : confirmed.style;
}

/** Full metadata reads may have started before a newer save response arrived. */
export function retainNewerAreaStyle(room: Room, incoming: Area, previous?: Area): Area {
  const next = areaStyleContract(room, incoming),
    old = areaStyleContract(room, previous ?? null);
  return previous &&
    next.status === 'modern' &&
    old.status === 'modern' &&
    previous.id === incoming.id &&
    old.style.theme_revision > next.style.theme_revision
    ? { ...incoming, ...old.style }
    : incoming;
}
