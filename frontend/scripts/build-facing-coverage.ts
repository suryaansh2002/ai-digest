import { readFileSync, writeFileSync } from 'node:fs';
import { CATALOG } from '../src/game/catalog';
import production from '../art/furniture-facings.json' with { type: 'json' };
import { supportedRotations } from '../src/game/itemPose';
import { rotationNote } from '../src/game/rotationDecisions';
import approved from '../../docs/issue-3/facing-candidates.json' with { type: 'json' };
import scout from '../../docs/issue-3/scout-facing-candidates.json' with { type: 'json' };

const base = new Set(approved.items.map((item) => item.key));
// Entries whose native views are registered in the catalogue today (the accepted sofas and the #90 adoption).
const registered = new Map(
  CATALOG.filter((entry) => entry.facings).map((entry) => [
    entry.key,
    supportedRotations(entry).join('/'),
  ]),
);
const turnedKeys = new Set(
  production.items
    .filter((row) => 'rotate' in row)
    .map((row) => row.key.replace(/_(90|180|270)$/, '')),
);
const found = new Map(
  scout.items.map((item) => [item.key, item.views.map((view) => view.rotation).join('/')]),
);
const quote = (value: unknown) => `"${String(value).replaceAll('"', '""')}"`;
const rows = CATALOG.filter((entry) => entry.placement).map((entry) => [
  entry.key,
  entry.name,
  entry.placement,
  `${entry.footprint!.w}x${entry.footprint!.h}`,
  base.has(entry.key)
    ? 'accepted starter set'
    : registered.has(entry.key)
      ? turnedKeys.has(entry.key)
        ? 'turned picture registered (#90): flat or plan-view art only'
        : 'native views registered (#90)'
      : found.has(entry.key)
        ? 'additional native candidates'
        : entry.placement === 'wall'
          ? 'front-facing wall item; no extra view verified'
          : 'no matching extra native view verified',
  base.has(entry.key) ? '0/90/180/270' : (registered.get(entry.key) ?? found.get(entry.key) ?? '0'),
  rotationNote(entry) ?? 'turns',
  'Existing horizontal mirror; no separate Flip drawing needed',
]);
const csv =
  'key,name,placement,base_footprint,scout_status,native_angles,rotation_decision,flip\n' +
  rows.map((row) => row.map(quote).join(',')).join('\n') +
  '\n';
const target = new URL('../../docs/issue-3/facing-coverage.csv', import.meta.url);
if (process.argv.includes('--check')) {
  if (readFileSync(target, 'utf8') !== csv) throw new Error('Facing coverage is stale');
} else writeFileSync(target, csv);
console.log(
  `Checked coverage for ${rows.length} placeable entries: ${base.size} accepted + ${registered.size - base.size} adopted (${turnedKeys.size} turned)`,
);
