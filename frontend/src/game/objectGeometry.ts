import type { Item } from '../data/items';
import { CATALOG_BY_KEY } from './catalog';
import { resolveOwnedItemPose } from './itemPose';
import { isLightObject, LIGHT_OBJECTS } from './lightObjects';
import { TILE_SIZE } from './config';

export function objectSpriteGeometry(item: Item) {
  if (!item.is_placed || item.tile_x === null || item.tile_y === null) return null;
  let pose;
  try {
    pose = resolveOwnedItemPose(CATALOG_BY_KEY[item.item_key], item);
  } catch {
    return null;
  }
  const left = item.tile_x * TILE_SIZE + (pose.footprint.w * TILE_SIZE - pose.sprite.w) / 2;
  const bottom = (item.tile_y + pose.footprint.h) * TILE_SIZE;
  const top = bottom - pose.sprite.h;
  return {
    left,
    top,
    bottom,
    width: pose.sprite.w,
    flipped: pose.flipped,
  };
}
export function lightGeometry(item: Item) {
  if (!isLightObject(item.item_key)) return null;
  const box = objectSpriteGeometry(item);
  if (!box) return null;
  const spec = LIGHT_OBJECTS[item.item_key];
  return {
    ...box,
    spec,
    x: box.left + (box.flipped ? box.width - 1 - spec.anchor[0] : spec.anchor[0]),
    y: box.top + spec.anchor[1],
  };
}
