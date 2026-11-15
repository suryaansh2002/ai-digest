import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { describe, expect, it, vi } from 'vitest';
import type Phaser from 'phaser';
import { CATALOG } from '../src/game/catalog';
import art from '../src/game/roomArt.generated.json';
import facings from '../src/game/furnitureFacings.generated.json';
import { ITEM_SHEETS, itemSheetKey, loadItemSheets, preparedSprite } from '../src/game/itemSheets';

describe('prepared room artwork', () => {
  it('retains old-sheet defaults and maps all selected artwork to real bounded images', () => {
    const original = CATALOG.filter(
      (entry) => !(entry.key in art.frames) && entry.spriteSheet !== 'interactive_objects',
    );
    expect(original).toHaveLength(51); // 50 + the wooden parquet floor (#88)
    expect(original.every((entry) => itemSheetKey(entry) === 'interiors')).toBe(true);
    expect(Object.keys(art.frames)).toHaveLength(113);
    const counts = { interiors: 0, room_furniture: 0 };
    for (const key of Object.keys(art.frames) as Array<keyof typeof art.frames>) {
      const { spriteSheet, sprite } = preparedSprite(key);
      const sheet = ITEM_SHEETS[spriteSheet];
      counts[spriteSheet]++;
      expect(sprite.x).toBeGreaterThanOrEqual(0);
      expect(sprite.y).toBeGreaterThanOrEqual(0);
      expect(sprite.w).toBeGreaterThan(0);
      expect(sprite.h).toBeGreaterThan(0);
      expect(sprite.x + sprite.w).toBeLessThanOrEqual(sheet.width);
      expect(sprite.y + sprite.h).toBeLessThanOrEqual(sheet.height);
    }
    expect(counts).toEqual({ interiors: 2, room_furniture: 111 });
    for (const sheet of Object.values(ITEM_SHEETS)) {
      const png = readFileSync(new URL(`../public${sheet.url}`, import.meta.url));
      expect(png.subarray(0, 8).toString('hex')).toBe('89504e470d0a1a0a');
      expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([sheet.width, sheet.height]);
    }
    for (const metadata of [art, facings]) {
      const png = readFileSync(new URL(`../public${metadata.sheet.url}`, import.meta.url));
      expect(createHash('sha256').update(png).digest('hex')).toBe(metadata.sheet.sha256);
    }
    expect(Object.keys(facings.frames)).toHaveLength(55); // 6 sofa views + 15 native + 18 turned (#90) + 16 bed views (#108)
  });

  it('queues only uncached sheets', () => {
    const image = vi.fn();
    const scene = {
      textures: { exists: (key: string) => key === 'interiors' },
      load: { image },
    } as unknown as Phaser.Scene;
    loadItemSheets(scene);
    expect(image).toHaveBeenCalledTimes(3);
    expect(image).toHaveBeenCalledWith('interactive_objects', ITEM_SHEETS.interactive_objects.url);
    expect(image).toHaveBeenCalledWith('room_furniture', art.sheet.url);
    expect(image).toHaveBeenCalledWith('furniture_facings', ITEM_SHEETS.furniture_facings.url);
  });
});
