import type { CatalogEntry } from '../src/game/catalog';
import { OBJECT_DEFINITIONS } from '../src/game/objectDefinitions';

/** Capability seed is safe on the pinned pre-object upgrade schemas too. */
export function objectSeed(entries: readonly CatalogEntry[]): string {
  const rows = entries.map(({ key }) => {
    const rule = OBJECT_DEFINITIONS[key];
    const media = rule?.mediaKeys ?? [];
    if (![key, ...media].every((value) => /^[a-z][a-z0-9_]*$/.test(value)))
      throw new Error('Invalid object key');
    return `    ('${key}', '${rule?.action ?? 'none'}', array[${media.map((value) => `'${value}'`).join(',')}]::text[])`;
  });
  const update = `update public.catalog c set object_action=v.action,object_media_keys=v.media\nfrom (values\n${rows.join(',\n')}\n) as v(key,action,media) where c.key=v.key;`;
  return `-- Object capabilities are server-validated; old schemas skip this tail.
do $object_seed$ begin
  if exists(select 1 from information_schema.columns where table_schema='public' and table_name='catalog' and column_name='object_action') then
    execute '${update.replaceAll("'", "''")}';
  end if;
end $object_seed$;
`;
}
