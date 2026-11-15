// The economy in one place: reward amounts (mirroring the database), the mini-game payout, and the
// price bands every catalogue item must sit inside. Price new items with `priceBand`, then run
// `npm run economy` to see what the change does to how long the house takes to furnish.
// Rewards themselves are paid by database functions; tests/economy.test.ts keeps these copies honest.

import type { CatalogEntry } from './catalog';

/** Mirrors create_room and quest_post_after (migrations 0006 and 0008). */
export const REWARDS = {
  startingCoins: 200,
  firstPhotoOfDay: 10,
  /** Paid to the second poster on top of the first-photo reward, when both have posted that day. */
  bothPostedBonus: 20,
  streakMilestoneEvery: 7,
  streakMilestoneBonus: 50,
  eggPrice: 50,
} as const;

/** Mini-game income. A deliberate supplement to photos, not a second job (issue #14). */
export const MINIGAMES = {
  coinsPerGame: 5,
  dailyCapPerPerson: 20,
} as const;

/**
 * Cosy-time income (issue #23, claim_cosy_time in migration 0028): staying on the same piece of furniture as your
 * partner for about 30 seconds. A small garnish, not a job: at most 3 claims of 2 coins per person per day, so the
 * house gets at most 12 coins a day from it. Not part of the income model's scenarios on purpose.
 */
export const COSY = {
  coinsPerClaim: 2,
  claimsPerDayPerPerson: 3,
  /** The server refuses a claim sooner than this after the same person's last one. */
  minGapSeconds: 25,
} as const;

export const GARDEN_DISCOUNT = 0.8;

export type Area = 'indoor' | 'garden';
export type PriceClass = 'furniture' | 'floorDecor' | 'rug' | 'wallDecor' | 'food' | 'egg';

/** Inclusive price ranges for indoor items, taken from the existing catalogue (rounded outward). */
export const INDOOR_BANDS: Record<PriceClass, readonly [number, number]> = {
  furniture: [15, 180],
  floorDecor: [20, 45],
  rug: [25, 60],
  wallDecor: [25, 60],
  food: [5, 12],
  egg: [REWARDS.eggPrice, REWARDS.eggPrice],
};

export function priceClass(entry: Pick<CatalogEntry, 'kind' | 'placement'>): PriceClass | null {
  if (entry.kind === 'food') return 'food';
  if (entry.kind === 'egg') return 'egg';
  if (entry.kind === 'furniture') return 'furniture';
  if (entry.kind === 'decor') {
    return entry.placement === 'rug'
      ? 'rug'
      : entry.placement === 'wall'
        ? 'wallDecor'
        : 'floorDecor';
  }
  return null; // wall and floor themes are free
}

/** Allowed [min, max] for an item. Garden items sit about 20% lower because the garden is optional. */
export function priceBand(
  entry: Pick<CatalogEntry, 'kind' | 'placement'>,
  area: Area = 'indoor',
): readonly [number, number] | null {
  const cls = priceClass(entry);
  if (!cls) return null;
  const [lo, hi] = INDOOR_BANDS[cls];
  if (area === 'indoor' || cls === 'egg' || cls === 'food') return [lo, hi];
  return [Math.round(lo * GARDEN_DISCOUNT), Math.round(hi * GARDEN_DISCOUNT)];
}
