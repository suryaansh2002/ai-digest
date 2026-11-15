/** Export actual catalogue views for the offline #21 audit, without changing gameplay. */
import { createHash } from 'node:crypto';
import { readFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { CATALOG } from '../src/game/catalog';
import { CHARACTERS, characterLayout, characterSheet } from '../src/game/characters';
import { ITEM_SHEETS } from '../src/game/itemSheets';
import { resolveItemPose, supportedRotations } from '../src/game/itemPose';

const root = new URL('../../', import.meta.url);
const target = new URL('docs/issue-21/phase-1/catalogue.json', root);
const hash = (path: string) =>
  createHash('sha256')
    .update(readFileSync(new URL(path, root)))
    .digest('hex');
// Review proposals, not runtime capabilities. Require two-family fit evidence.
const pairCandidates = new Set([
  'bed_double_blue',
  'bed_double_olive',
  'sofa_basic',
  'sofa_cream',
  'sofa_cozy_rose',
  'sofa_cozy_grey',
]);
const candidates = CATALOG.filter(
  (entry) =>
    entry.kind === 'furniture' &&
    /^(bed_|sofa_|armchair_|dining_chair_|dining_bench_)|^(bench|stool|study_chair|study_rolling_chair|vanity_stool|bedroom_bench_cream|stool_round_oak)$/.test(
      entry.key,
    ),
);
const payload = {
  schemaVersion: 1,
  status: 'Audit only: no interaction enabled; capacities and anchors require visual approval.',
  inputs: Object.fromEntries(
    [
      'frontend/src/game/catalog.ts',
      'frontend/src/game/itemSheets.ts',
      'frontend/src/game/itemPose.ts',
      'frontend/src/game/characters.ts',
      'frontend/src/game/characterPresets.generated.json',
      'frontend/art/character-presets.json',
      'frontend/src/game/roomArt.generated.json',
      'frontend/src/game/furnitureFacings.generated.json',
      ...Object.values(ITEM_SHEETS).map((sheet) => `frontend/public${sheet.url}`),
    ].map((path) => [path, hash(path)]),
  ),
  characters: Object.entries(CHARACTERS).map(([key, character]) => ({
    key,
    ...character,
    layout: characterLayout(key),
    sheets: Object.fromEntries(
      (['idle', 'run'] as const).map((action) => {
        const path = `frontend/public${characterSheet(key, action)}`;
        return [action, { path, sha256: hash(path) }];
      }),
    ),
  })),
  items: candidates.map((entry) => ({
    key: entry.key,
    name: entry.name,
    action: entry.key.startsWith('bed_') ? 'sleep' : 'sit',
    proposedCapacity: pairCandidates.has(entry.key) ? 2 : 1,
    capacityStatus: 'Proposal only; approve using both character families before enabling.',
    views: supportedRotations(entry).flatMap((rotation) =>
      [false, true].map((flipped) => {
        const pose = resolveItemPose(entry, rotation, flipped);
        return {
          rotation,
          flipped,
          footprint: pose.footprint,
          sprite: pose.sprite,
          path: `frontend/public${ITEM_SHEETS[pose.spriteSheet].url}`,
        };
      }),
    ),
  })),
};
const contents = `${JSON.stringify(payload, null, 2)}\n`;
if (process.argv.includes('--check')) {
  if (readFileSync(target, 'utf8') !== contents) throw new Error('Stale issue #21 catalogue audit');
} else {
  mkdirSync(new URL('./', target), { recursive: true });
  writeFileSync(target, contents);
}
console.log(
  `${process.argv.includes('--check') ? 'Checked' : 'Wrote'} ${fileURLToPath(target)}: ` +
    `${payload.characters.length} characters, ${payload.items.length} items, ` +
    `${payload.items.reduce((sum, item) => sum + item.views.length, 0)} views including flips.`,
);
