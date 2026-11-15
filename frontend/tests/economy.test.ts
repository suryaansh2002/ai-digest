import { readdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { CATALOG } from '../src/game/catalog';
import {
  COSY,
  GARDEN_DISCOUNT,
  INDOOR_BANDS,
  MINIGAMES,
  priceBand,
  priceClass,
  REWARDS,
} from '../src/game/economy';
import {
  averageItemPrice,
  catalogueCost,
  dailyIncome,
  daysToAfford,
  furnishingCost,
  HOUSE,
  SCENARIOS,
} from '../src/game/economyModel';

const migrations = resolve(process.cwd(), '../backend/supabase/migrations');
/** The newest migration that (re)defines a function is the one that is live. */
function latestDefinition(name: string): string {
  const files = readdirSync(migrations)
    .filter((f) => f.endsWith('.sql'))
    .sort();
  const found = files.filter((f) =>
    readFileSync(resolve(migrations, f), 'utf8').includes(`function public.${name}(`),
  );
  const last = found.at(-1);
  if (!last) throw new Error(`no migration defines ${name}`);
  const sql = readFileSync(resolve(migrations, last), 'utf8');
  return sql.slice(sql.indexOf(`function public.${name}(`));
}

describe('rewards match the database', () => {
  it('quest rewards in the latest quest_post_after', () => {
    const sql = latestDefinition('quest_post_after');
    expect(sql).toMatch(new RegExp(`bonus int := ${REWARDS.firstPhotoOfDay};`));
    expect(sql).toMatch(new RegExp(`bonus := bonus \\+ ${REWARDS.bothPostedBonus} \\+`));
    expect(sql).toMatch(
      new RegExp(
        `new_streak % ${REWARDS.streakMilestoneEvery} = 0 then ${REWARDS.streakMilestoneBonus}`,
      ),
    );
  });

  it('mini-game coins in the latest award_game_coins (the migration says a test checks this)', () => {
    const sql = latestDefinition('award_game_coins');
    expect(sql).toMatch(new RegExp(`v_per_game int := ${MINIGAMES.coinsPerGame};`));
    expect(sql).toMatch(new RegExp(`v_daily_cap int := ${MINIGAMES.dailyCapPerPerson};`));
  });

  it('cosy-time coins in claim_cosy_time (issue #23)', () => {
    const sql = latestDefinition('claim_cosy_time');
    expect(sql).toMatch(new RegExp(`c_amount constant integer := ${COSY.coinsPerClaim};`));
    expect(sql).toMatch(new RegExp(`c_cap constant integer := ${COSY.claimsPerDayPerPerson};`));
    expect(sql).toMatch(
      new RegExp(`c_gap constant interval := interval '${COSY.minGapSeconds} seconds';`),
    );
  });

  it('cosy time stays a garnish: the house earns at most 12 a day from it', () => {
    expect(2 * COSY.coinsPerClaim * COSY.claimsPerDayPerPerson).toBe(12);
    expect(2 * COSY.coinsPerClaim * COSY.claimsPerDayPerPerson).toBeLessThan(
      dailyIncome(SCENARIOS[2]).total / 2,
    );
  });

  it('starting coins and egg price', () => {
    const all = readdirSync(migrations)
      .filter((f) => /^\d{4}_.*start_coins.*\.sql$/.test(f))
      .map((f) => readFileSync(resolve(migrations, f), 'utf8'))
      .join('\n');
    expect(all).toContain(`set default ${REWARDS.startingCoins}`);
    expect(CATALOG.find((c) => c.kind === 'egg')?.price).toBe(REWARDS.eggPrice);
  });
});

describe('price bands', () => {
  it('every purchasable catalogue item is priced inside its band', () => {
    const outside = CATALOG.filter((c) => c.purchasable)
      .map((c) => ({ c, band: priceBand(c) }))
      .filter(({ c, band }) => band && (c.price < band[0] || c.price > band[1]))
      .map(({ c, band }) => `${c.key}: ${c.price} not in ${band?.join('-')}`);
    expect(outside).toEqual([]);
  });

  it('themes are free and have no band', () => {
    expect(priceClass({ kind: 'wall' })).toBeNull();
    expect(priceBand({ kind: 'floor' })).toBeNull();
  });

  it('garden items sit 20% below the indoor band, but food and eggs do not', () => {
    expect(GARDEN_DISCOUNT).toBe(0.8);
    expect(priceBand({ kind: 'furniture', placement: 'floor' }, 'garden')).toEqual([12, 144]);
    expect(priceBand({ kind: 'food' }, 'garden')).toEqual(INDOOR_BANDS.food);
    expect(priceBand({ kind: 'egg' }, 'garden')).toEqual(INDOOR_BANDS.egg);
  });
});

describe('economy model', () => {
  it('reproduces the issue arithmetic for a couple posting every day', () => {
    const devoted = dailyIncome(SCENARIOS[0]);
    expect(devoted.photos).toBeCloseTo(40);
    expect(devoted.streak).toBeCloseTo(50 / 7);
    expect(devoted.minigames).toBe(2 * MINIGAMES.dailyCapPerPerson);
  });

  it('streak bonuses need a full week of both posting', () => {
    expect(dailyIncome({ name: 'x', bothPostDays: 6, onePostDays: 1, minigameUse: 0 }).streak).toBe(
      0,
    );
  });

  it('keeps furnishing pace in a healthy range (retune prices or the cap if this fails)', () => {
    const cost = furnishingCost();
    const [devoted, typical, casual] = SCENARIOS.map((s) => dailyIncome(s).total);
    expect(daysToAfford(cost.oneRoom, casual)).toBeLessThanOrEqual(21); // a first extra room within three weeks
    expect(daysToAfford(cost.wholeHouse, devoted)).toBeGreaterThanOrEqual(30); // never done in under a month
    expect(daysToAfford(cost.wholeHouse, typical)).toBeGreaterThanOrEqual(60);
    expect(daysToAfford(cost.wholeHouse, casual)).toBeLessThanOrEqual(200);
  });

  it('owning the whole catalogue is a long game for everyone, but not endless', () => {
    const { coins } = catalogueCost();
    const [devoted, typical, casual] = SCENARIOS.map((s) => dailyIncome(s).total);
    expect(daysToAfford(coins, devoted)).toBeGreaterThanOrEqual(60); // not finished in under two months
    expect(daysToAfford(coins, typical)).toBeGreaterThanOrEqual(120);
    expect(daysToAfford(coins, casual)).toBeLessThanOrEqual(450); // a casual couple still gets there within about a year
  });

  it('the model price assumption still matches a realistic real room', () => {
    // A typical furnished room: seven pieces of furniture, three wall decor, two floor decor or rugs.
    const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;
    const priced = (pick: (c: (typeof CATALOG)[number]) => boolean) =>
      mean(CATALOG.filter((c) => c.purchasable && c.price > 0 && pick(c)).map((c) => c.price));
    const room =
      7 * priced((c) => c.kind === 'furniture') +
      3 * priced((c) => c.kind === 'decor' && c.placement === 'wall') +
      2 * priced((c) => c.kind === 'decor' && c.placement !== 'wall');
    expect(HOUSE.itemsPerRoom).toBe(12);
    const modelled = HOUSE.itemsPerRoom * averageItemPrice();
    expect(Math.abs(room - modelled) / modelled).toBeLessThan(0.15); // retune the model if the catalogue drifts
  });

  it('mini-games add to photo income without dominating a typical couple', () => {
    const typical = dailyIncome(SCENARIOS[1]);
    expect(typical.minigames).toBeLessThan(typical.photos);
  });

  it('never goes negative or divides by zero', () => {
    expect(daysToAfford(100, 10)).toBe(0);
    expect(daysToAfford(1000, 100, 0)).toBe(10);
  });
});
