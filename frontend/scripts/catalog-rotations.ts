import type { CatalogEntry } from '../src/game/catalog';
import { resolveItemPose, supportedRotations } from '../src/game/itemPose';

/** One source of truth, with a schema-aware tail for pinned old-schema rehearsals. */
export function rotationSeed(entries: readonly CatalogEntry[]): string {
  const rows = entries.map((entry) => {
    // Keys enter a dollar-quoted block below; allow only the existing catalogue grammar.
    if (!/^[a-z][a-z0-9_]*$/.test(entry.key))
      throw new Error(`Invalid catalogue key: ${entry.key}`);
    if (entry.facings && !entry.placement) throw new Error(`Non-placeable facings: ${entry.key}`);
    const angles = supportedRotations(entry);
    if (entry.placement) for (const angle of angles) resolveItemPose(entry, angle);
    return `    ('${entry.key}', array[${angles.join(',')}]::smallint[])`;
  });
  if (!rows.length) throw new Error('Cannot seed an empty rotation catalogue');
  const update = `update public.catalog c set allowed_rotations=v.angles\nfrom (values\n${rows.join(',\n')}\n) as v(key,angles) where c.key=v.key;`;
  const quoted = `'${update.replaceAll("'", "''")}'`;
  return `-- The same seed must also run on the pinned pre-0021 upgrade schemas.
do $rotation_seed$
begin
  if exists (select 1 from information_schema.columns where table_schema='public'
    and table_name='catalog' and column_name='allowed_rotations') then
    execute ${quoted};
  end if;
end
$rotation_seed$;
`;
}
