import type { CatalogEntry, Rect, Rotation } from './catalog';
import { ITEM_SHEETS, itemSheetKey, type ItemSheetKey } from './itemSheets';
import { TILE_SIZE } from './config';

const ROTATIONS: readonly Rotation[] = [0, 90, 180, 270];

/** Only an absent legacy field defaults to zero; malformed modern values stay invalid. */
export function itemRotation(item: { rotation?: Rotation }): Rotation {
  return item.rotation === undefined ? 0 : item.rotation;
}

export function resolveOwnedItemPose(
  entry: CatalogEntry,
  item: { rotation?: Rotation; flipped: boolean },
): ItemPose {
  return resolveItemPose(entry, itemRotation(item), item.flipped);
}

/** Retain grabs on overhanging artwork as well as the footprint, so tall sprites do not jump on drag. */
export function itemDragGrab(
  entry: CatalogEntry,
  rotation: Rotation,
  offset: { x: number; y: number },
) {
  const { footprint, sprite } = resolveItemPose(entry, rotation);
  const left = (footprint.w - sprite.w / TILE_SIZE) / 2;
  const minX = Math.min(0, Math.floor(left));
  const maxX = Math.max(footprint.w - 1, Math.floor(left + sprite.w / TILE_SIZE));
  const minY = Math.min(0, Math.floor(footprint.h - sprite.h / TILE_SIZE));
  return {
    x: Math.max(minX, Math.min(maxX, offset.x)),
    y: Math.max(minY, Math.min(footprint.h, offset.y)),
  };
}

export type ItemPose = {
  rotation: Rotation;
  flipped: boolean;
  sprite: Rect;
  spriteSheet: ItemSheetKey;
  footprint: { w: number; h: number };
};

function invalid(entry: CatalogEntry, detail: string): never {
  throw new Error(`Invalid item pose for ${entry.key}: ${detail}`);
}

/** Derive capabilities from artwork, without a separate rotatable flag. */
export function supportedRotations(entry: CatalogEntry): Rotation[] {
  for (const angle of Object.keys(entry.facings ?? {})) {
    if (!['90', '180', '270'].includes(angle)) invalid(entry, `unsupported facing ${angle}`);
    const facing = entry.facings?.[Number(angle) as Exclude<Rotation, 0>];
    if (!facing?.sprite) invalid(entry, `missing artwork for ${angle}`);
  }
  return ROTATIONS.filter((angle) => angle === 0 || entry.facings?.[angle] !== undefined);
}

function checkedRotation(entry: CatalogEntry, rotation: unknown): Rotation {
  const available = supportedRotations(entry);
  if (!available.some((angle) => angle === rotation))
    invalid(entry, `unsupported rotation ${String(rotation)}`);
  return rotation as Rotation;
}

export function nextItemRotation(entry: CatalogEntry, current: unknown): Rotation {
  const rotation = checkedRotation(entry, current);
  const available = supportedRotations(entry);
  return available[(available.indexOf(rotation) + 1) % available.length];
}

/** Strict modern pose reader: legacy defaults belong at the snapshot/data boundary. */
export function resolveItemPose(entry: CatalogEntry, rotation: unknown, flipped = false): ItemPose {
  const angle = checkedRotation(entry, rotation);
  const fp = entry.footprint;
  if (!entry.placement || !fp || ![fp.w, fp.h].every((n) => Number.isInteger(n) && n > 0)) {
    invalid(entry, 'not a placeable item with a valid footprint');
  }
  if (typeof flipped !== 'boolean') invalid(entry, 'flip must be a boolean');
  const facing = angle === 0 ? undefined : entry.facings?.[angle];
  const sprite = facing?.sprite ?? entry.sprite;
  const spriteSheet = facing?.spriteSheet ?? itemSheetKey(entry);
  if (!Object.hasOwn(ITEM_SHEETS, spriteSheet)) invalid(entry, 'unknown artwork sheet');
  const sheet = ITEM_SHEETS[spriteSheet];
  if (
    !sprite ||
    !sheet ||
    ![sprite.x, sprite.y, sprite.w, sprite.h].every(Number.isInteger) ||
    sprite.x < 0 ||
    sprite.y < 0 ||
    sprite.w <= 0 ||
    sprite.h <= 0 ||
    sprite.x + sprite.w > sheet.width ||
    sprite.y + sprite.h > sheet.height
  ) {
    invalid(entry, 'missing or out-of-bounds native artwork');
  }
  const quarterTurn = angle === 90 || angle === 270;
  return {
    rotation: angle,
    flipped,
    sprite: { ...sprite },
    spriteSheet,
    footprint: quarterTurn ? { w: fp.h, h: fp.w } : { ...fp },
  };
}

/** Clockwise tile offset within the footprint, then horizontal mirror in that view. */
export function transformItemTile(
  entry: CatalogEntry,
  tile: { x: number; y: number },
  rotation: unknown,
  flipped = false,
): { x: number; y: number } {
  const pose = resolveItemPose(entry, rotation, flipped);
  const base = entry.footprint!;
  if (
    !Number.isInteger(tile.x) ||
    !Number.isInteger(tile.y) ||
    tile.x < 0 ||
    tile.y < 0 ||
    tile.x >= base.w ||
    tile.y >= base.h
  ) {
    invalid(entry, 'tile offset outside the base footprint');
  }
  let x = tile.x;
  let y = tile.y;
  switch (pose.rotation) {
    case 90:
      [x, y] = [base.h - 1 - tile.y, tile.x];
      break;
    case 180:
      [x, y] = [base.w - 1 - tile.x, base.h - 1 - tile.y];
      break;
    case 270:
      [x, y] = [tile.y, base.w - 1 - tile.x];
      break;
  }
  return { x: flipped ? pose.footprint.w - 1 - x : x, y };
}
