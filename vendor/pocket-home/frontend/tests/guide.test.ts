import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { CATALOG } from '../src/game/catalog';
import { SPECIES } from '../src/game/pets';
import { BOTH_POSTED_BONUS, POST_COINS, WEEK_BONUS } from '../src/lib/streak';

describe('the guide matches the code', () => {
  const guide = readFileSync(resolve(process.cwd(), '../docs/GUIDE.md'), 'utf8');
  it('lists every pet with its rarity and chance', () => {
    for (const s of SPECIES)
      expect(guide, s.name).toContain(`| ${s.name} | ${s.rarity} | ${s.weight}% |`);
  });
  it('states the coin rules that the code uses', () => {
    expect(guide).toContain(`| Post your first photo of the day | +${POST_COINS} |`);
    expect(guide).toContain(`+${BOTH_POSTED_BONUS} extra`);
    expect(guide).toContain(`+${WEEK_BONUS} extra`);
    expect(guide).toContain('starts with **200 coins**');
  });
  it('has an up-to-date price for every purchasable item (run `npm run catalog:sync` if this fails)', () => {
    for (const c of CATALOG.filter(
      (c) => c.purchasable && c.kind !== 'wall' && c.kind !== 'floor',
    )) {
      expect(guide, c.name).toMatch(new RegExp(`\\| ${c.name} \\| ${c.price} \\|`));
    }
  });
  it('covers the main topics', () => {
    for (const h of [
      '## Coins: how to earn and spend',
      '## Daily photos',
      '## Decorating your room',
      '## Pets',
      '## Settings',
      '## Quick reference: what results in what',
    ]) {
      expect(guide).toContain(h);
    }
  });
});
