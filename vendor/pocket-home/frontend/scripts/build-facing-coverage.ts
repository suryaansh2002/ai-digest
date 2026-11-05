import { readFileSync, writeFileSync } from 'node:fs';
import { CATALOG } from '../src/game/catalog';
import approved from '../../docs/issue-3/facing-candidates.json' with { type: 'json' };
import scout from '../../docs/issue-3/scout-facing-candidates.json' with { type: 'json' };

const base = new Set(approved.items.map((item) => item.key));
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
    : found.has(entry.key)
      ? 'additional native candidates'
      : entry.placement === 'wall'
        ? 'front-facing wall item; no extra view verified'
        : 'no matching extra native view verified',
  base.has(entry.key) ? '0/90/180/270' : (found.get(entry.key) ?? '0'),
  'Existing horizontal mirror; no separate Flip drawing needed',
]);
const csv =
  'key,name,placement,base_footprint,scout_status,native_angles,flip\n' +
  rows.map((row) => row.map(quote).join(',')).join('\n') +
  '\n';
const target = new URL('../../docs/issue-3/facing-coverage.csv', import.meta.url);
if (process.argv.includes('--check')) {
  if (readFileSync(target, 'utf8') !== csv) throw new Error('Facing coverage is stale');
} else writeFileSync(target, csv);
console.log(
  `Checked coverage for ${rows.length} placeable entries: ${base.size} accepted + ${found.size} additional candidates`,
);
