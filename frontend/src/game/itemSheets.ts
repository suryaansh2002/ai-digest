import type Phaser from 'phaser';
import type { Rect } from './catalog';
import art from './roomArt.generated.json' with { type: 'json' };
import objects from './objectArt.generated.json' with { type: 'json' };
import facings from './furnitureFacings.generated.json' with { type: 'json' };

/** Image coordinates are native pixels; every consumer uses this same registry. */
export const ITEM_SHEETS = {
  interactive_objects: { url: objects.url, width: objects.width, height: objects.height },
  interiors: { url: '/assets/limezu/interiors.png', width: 256, height: 1424 },
  room_furniture: {
    url: art.sheet.url,
    width: art.sheet.width,
    height: art.sheet.height,
  },
  furniture_facings: {
    url: facings.sheet.url,
    width: facings.sheet.width,
    height: facings.sheet.height,
  },
} as const;

export type ItemSheetKey = keyof typeof ITEM_SHEETS;
export type PreparedArtKey = keyof typeof art.frames;
export type PreparedFacingKey = keyof typeof facings.frames;

export function preparedFacing(key: PreparedFacingKey): {
  spriteSheet: 'furniture_facings';
  sprite: Rect;
} {
  const { sheet, ...sprite } = facings.frames[key];
  if (sheet !== 'furniture_facings') throw new Error(`Unknown facing sheet: ${sheet}`);
  return { spriteSheet: 'furniture_facings', sprite };
}

export function itemSheetKey(entry: { spriteSheet?: ItemSheetKey }): ItemSheetKey {
  return entry.spriteSheet ?? 'interiors';
}

export function itemSheet(entry: { spriteSheet?: ItemSheetKey }) {
  return ITEM_SHEETS[itemSheetKey(entry)];
}

/** Kept separate from shop entries: Phase 2 prepares art without adding purchases. */
export function preparedSprite(key: PreparedArtKey): {
  spriteSheet: 'interiors' | 'room_furniture';
  sprite: Rect;
} {
  const { sheet, ...sprite } = art.frames[key];
  if (sheet !== 'interiors' && sheet !== 'room_furniture') {
    throw new Error(`Unknown prepared image sheet: ${sheet}`);
  }
  return { spriteSheet: sheet, sprite };
}

export function loadItemSheets(scene: Pick<Phaser.Scene, 'load' | 'textures'>) {
  for (const [key, sheet] of Object.entries(ITEM_SHEETS)) {
    if (!scene.textures.exists(key)) scene.load.image(key, sheet.url);
  }
}
