import { CATALOG_BY_KEY, type Interaction } from './catalog';
import type { Tile } from './grid';
import { rectOf, type PlacedItem } from './placement';

/** What tapping this tile launches: the first placed piece of furniture covering it that has an interaction. */
export function launchAt(
  items: PlacedItem[],
  tile: Tile,
): Extract<Interaction, { type: 'launch' }>['target'] | null {
  for (const item of items) {
    const interaction = CATALOG_BY_KEY[item.key]?.interaction;
    if (interaction?.type !== 'launch') continue;
    const r = rectOf(item);
    if (tile.x >= r.x && tile.x < r.x + r.w && tile.y >= r.y && tile.y < r.y + r.h)
      return interaction.target;
  }
  return null;
}
