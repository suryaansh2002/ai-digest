// A small model of how fast a couple earns and how long furnishing takes. Pure, so the script
// (`npm run economy`) and the tests share it. Numbers are estimates, not promises.

import { CATALOG } from './catalog';
import { GARDEN_DISCOUNT, MINIGAMES, REWARDS } from './economy';

export type Scenario = {
  name: string;
  /** Days per week both partners post (each earns, plus the both-posted bonus). */
  bothPostDays: number;
  /** Days per week only one partner posts. */
  onePostDays: number;
  /** Fraction of the daily mini-game cap each person reaches, on average. */
  minigameUse: number;
};

export const SCENARIOS: Scenario[] = [
  {
    name: 'Devoted (post together daily, play daily)',
    bothPostDays: 7,
    onePostDays: 0,
    minigameUse: 1,
  },
  {
    name: 'Typical (4 days together, 2 days one of you)',
    bothPostDays: 4,
    onePostDays: 2,
    minigameUse: 0.5,
  },
  {
    name: 'Casual (2 days together, 2 days one of you)',
    bothPostDays: 2,
    onePostDays: 2,
    minigameUse: 0.25,
  },
];

export type Income = { photos: number; streak: number; minigames: number; total: number };

/** Average coins per day for the whole house. A 7-day streak needs a post from both of you on 7 days running. */
export function dailyIncome(s: Scenario): Income {
  const {
    firstPhotoOfDay: first,
    bothPostedBonus,
    streakMilestoneBonus,
    streakMilestoneEvery,
  } = REWARDS;
  const week = s.bothPostDays * (2 * first + bothPostedBonus) + s.onePostDays * first;
  const streakWeek =
    s.bothPostDays >= streakMilestoneEvery ? (streakMilestoneBonus * 7) / streakMilestoneEvery : 0;
  const photos = week / 7;
  const streak = streakWeek / 7;
  const minigames = 2 * MINIGAMES.dailyCapPerPerson * s.minigameUse;
  return { photos, streak, minigames, total: photos + streak + minigames };
}

/** Furnishing assumptions. `itemsPerRoom` and the room counts are guesses until the new areas exist. */
export const HOUSE = { itemsPerRoom: 12, indoorRooms: 5, gardens: 1 } as const;

/** Mean price of what you can place today (furniture and decor), used for items that do not exist yet. */
export function averageItemPrice(): number {
  const items = CATALOG.filter(
    (c) => c.purchasable && (c.kind === 'furniture' || c.kind === 'decor'),
  );
  return items.reduce((sum, c) => sum + c.price, 0) / items.length;
}

/** Everything placeable that can be bought today: the cost of owning the whole catalogue. */
export function catalogueCost(): { items: number; coins: number } {
  const items = CATALOG.filter(
    (c) => c.purchasable && c.price > 0 && (c.kind === 'furniture' || c.kind === 'decor'),
  );
  return { items: items.length, coins: items.reduce((sum, c) => sum + c.price, 0) };
}

export type Furnishing = { oneRoom: number; wholeHouse: number };

export function furnishingCost(avg = averageItemPrice()): Furnishing {
  const room = HOUSE.itemsPerRoom * avg;
  return {
    oneRoom: room,
    wholeHouse: room * HOUSE.indoorRooms + room * GARDEN_DISCOUNT * HOUSE.gardens,
  };
}

/** Days until `cost` is affordable, counting the starting coins once. */
export function daysToAfford(
  cost: number,
  perDay: number,
  startingCoins: number = REWARDS.startingCoins,
): number {
  return Math.max(0, Math.ceil((cost - startingCoins) / perDay));
}
