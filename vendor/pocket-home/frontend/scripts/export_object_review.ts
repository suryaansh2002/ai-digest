/** Read the actual catalogue; do not import this review tool into gameplay. */
import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { CATALOG } from '../src/game/catalog';
import { CHARACTERS, characterLayout, characterSheet } from '../src/game/characters';
import { ITEM_SHEETS } from '../src/game/itemSheets';
import { resolveItemPose, supportedRotations } from '../src/game/itemPose';
import { priceBand } from '../src/game/economy';

const root = new URL('../../', import.meta.url);
const target = new URL('docs/issue-22/phase-1/catalogue.json', root);
const keys = new Set([
  'lamp_cream',
  'lamp_blue',
  'kitchen_tripod_lamp',
  'lamp_study_tall',
  'lamp_study_compact',
  'lamp_wide_shade',
  'fireplace',
]);
const inputs = new Map<string, string>();
function hash(path: string) {
  inputs.set(
    path,
    createHash('sha256')
      .update(readFileSync(new URL(path, root)))
      .digest('hex'),
  );
  return path;
}
for (const path of [
  'catalog.ts',
  'itemPose.ts',
  'itemSheets.ts',
  'characters.ts',
  'characterPresets.generated.json',
  'roomArt.generated.json',
  'furnitureFacings.generated.json',
  'economy.ts',
])
  hash(`frontend/src/game/${path}`);
hash('frontend/art/room-furniture.json');
hash('frontend/scripts/export_object_review.ts');
const items = CATALOG.filter((entry) => keys.has(entry.key)).map((entry) => ({
  key: entry.key,
  name: entry.name,
  price: entry.price,
  views: supportedRotations(entry).flatMap((rotation) =>
    [false, true].map((flipped) => {
      const pose = resolveItemPose(entry, rotation, flipped);
      return { ...pose, path: hash(`frontend/public${ITEM_SHEETS[pose.spriteSheet].url}`) };
    }),
  ),
}));
if (items.length !== keys.size) throw new Error('A scoped object is missing from the catalogue');
const characters = Object.entries(CHARACTERS).map(([key, value]) => ({
  key,
  name: value.name,
  family: value.family,
  layout: characterLayout(key),
  path: hash(`frontend/public${characterSheet(key, 'idle')}`),
}));
const furnitureBand = priceBand({ kind: 'furniture', placement: 'floor' });
const output =
  JSON.stringify(
    { schema: 1, items, characters, furnitureBand, inputs: Object.fromEntries(inputs) },
    null,
    2,
  ) + '\n';
if (process.argv.includes('--check')) {
  if (readFileSync(target, 'utf8') !== output) throw new Error('Object audit is stale');
} else {
  mkdirSync(new URL('./', target), { recursive: true });
  writeFileSync(target, output);
}
console.log(
  `Object audit: ${items.length} existing items, ${items.reduce((n, x) => n + x.views.length, 0)} views, ${characters.length} characters`,
);
