import { CATALOG_BY_KEY, type Rotation } from './catalog';
import type { Item } from '../data/items';
import { resolveOwnedItemPose } from './itemPose';
import type { FurnitureView } from './furnitureInteractionTypes';
import type { Tile } from './grid';
import { TILE_SIZE } from './config';
import type { Dir } from './movement';

export type FurnitureSpot = {
  id: string;
  x: number;
  y: number;
  approaches: Tile[];
  pose: string;
  facing: Dir;
  /** Degrees to turn the lying figure (turned beds), already mirrored for a flipped item. */
  angle?: 90 | 270;
};
export type FurnitureGeometry = {
  item: Item;
  action: 'sit' | 'sleep';
  view: FurnitureView;
  spots: FurnitureSpot[];
  x: number;
  y: number;
  width: number;
  height: number;
  fingerprint: string;
};

/** Includes legacy fields: a new placement may never reuse an old pose reservation. */
export function furnitureFingerprint(item: Item) {
  return JSON.stringify([
    item.id,
    item.item_key,
    item.area_id,
    item.is_placed,
    item.tile_x,
    item.tile_y,
    item.rotation ?? 0,
    item.flipped,
    item.placement_version ?? 0,
  ]);
}

/** Unbounded offsets are intentional: approach/exit points lie outside a footprint. */
export function transformFootprintPoint(
  point: Tile,
  w: number,
  h: number,
  rotation: Rotation,
  flipped = false,
): Tile {
  if (
    ![point.x, point.y, w, h].every(Number.isFinite) ||
    w <= 0 ||
    h <= 0 ||
    ![0, 90, 180, 270].includes(rotation)
  )
    throw new Error('Invalid furniture point');
  let { x, y } = point;
  if (rotation === 90) [x, y] = [h - 1 - y, x];
  else if (rotation === 180) [x, y] = [w - 1 - x, h - 1 - y];
  else if (rotation === 270) [x, y] = [y, w - 1 - x];
  const width = rotation === 90 || rotation === 270 ? h : w;
  return { x: flipped ? width - 1 - x : x, y };
}

export function furnitureGeometry(item: Item): FurnitureGeometry | null {
  if (!item.is_placed || item.tile_x === null || item.tile_y === null) return null;
  const entry = CATALOG_BY_KEY[item.item_key],
    interaction = entry?.interaction;
  if (!interaction || (interaction.type !== 'sit' && interaction.type !== 'sleep')) return null;
  const view = interaction.views[item.rotation ?? 0];
  if (!view) return null;
  let pose;
  try {
    pose = resolveOwnedItemPose(entry, item);
  } catch {
    return null;
  }
  const w = pose.footprint.w,
    h = pose.footprint.h;
  const left = (w * TILE_SIZE - pose.sprite.w) / 2,
    top = h * TILE_SIZE - pose.sprite.h;
  const x = item.tile_x * TILE_SIZE + left,
    y = item.tile_y * TILE_SIZE + top;
  const flip = (point: Tile) => ({ x: item.flipped ? w - 1 - point.x : point.x, y: point.y });
  const spots = view.spots.map((spot) => {
    const sx = left + spot.x,
      sy = top + spot.y;
    const col = Math.max(0, Math.min(w - 1, Math.floor(sx / TILE_SIZE))),
      row = Math.max(0, Math.min(h - 1, Math.floor(sy / TILE_SIZE)));
    let candidates: Tile[];
    if (interaction.type === 'sleep') {
      const side = spot.x < pose.sprite.w / 2 ? -1 : w;
      candidates = [
        { x: side, y: row },
        { x: col, y: h },
        { x: side, y: Math.min(h - 1, row + 1) },
      ];
    } else if (view.facing === 'down')
      candidates = [
        { x: col, y: h },
        { x: Math.max(0, col - 1), y: h },
        { x: Math.min(w - 1, col + 1), y: h },
      ];
    else if (view.facing === 'up')
      candidates = [
        { x: col, y: -1 },
        { x: Math.max(0, col - 1), y: -1 },
        { x: Math.min(w - 1, col + 1), y: -1 },
      ];
    else if (view.facing === 'left')
      candidates = [
        { x: -1, y: row },
        { x: -1, y: Math.min(h - 1, row + 1) },
        { x: -1, y: Math.max(0, row - 1) },
      ];
    else
      candidates = [
        { x: w, y: row },
        { x: w, y: Math.min(h - 1, row + 1) },
        { x: w, y: Math.max(0, row - 1) },
      ];
    const approaches = [
      ...new Map(
        candidates.map((t) => {
          const p = flip(t);
          return [`${p.x}:${p.y}`, { x: item.tile_x! + p.x, y: item.tile_y! + p.y }];
        }),
      ).values(),
    ];
    let label = interaction.type === 'sleep' ? `sleep-${view.sleepLength}` : view.facing;
    if (spot.id === 'B' && ['up', 'down'].includes(label)) label += '-pair';
    const facing =
      item.flipped && ['left', 'right'].includes(view.facing)
        ? view.facing === 'left'
          ? 'right'
          : 'left'
        : view.facing;
    return {
      id: spot.id,
      x: x + (item.flipped ? pose.sprite.w - 1 - spot.x : spot.x),
      y: y + spot.y,
      approaches,
      pose: label,
      facing,
      ...(view.angle
        ? { angle: item.flipped ? ((360 - view.angle) as 90 | 270) : view.angle }
        : {}),
    } as FurnitureSpot;
  });
  return {
    item,
    action: interaction.type,
    view,
    spots,
    x,
    y,
    width: pose.sprite.w,
    height: pose.sprite.h,
    fingerprint: furnitureFingerprint(item),
  };
}
