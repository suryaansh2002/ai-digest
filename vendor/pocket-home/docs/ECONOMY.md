# Economy

How coins come in, what things cost, and how to price something new. Code: `frontend/src/game/economy.ts` (numbers) and `economyModel.ts` (the model). Run `npm run economy` in `frontend/` to see the model.

## Coins in

Coins belong to the house, not to a person.

| Source | Amount |
|---|---|
| New house | 200 |
| First photo of the day | +10 (each of you) |
| Second person posts the same day | +20 bonus |
| Every 7th streak day | +50 |
| Extra photos (up to 5 a day) | nothing |
| Mini-games (issue #8) | about 5 a game, at most 20 a day per person |

Rewards are paid by database functions, so changing one is a migration plus an update to `quest_rewards_test.sql`. `tests/economy.test.ts` fails if `economy.ts` and the migrations disagree.

## What a couple earns (model output)

| Couple | Coins a day | Days to furnish one room | Days to furnish the whole house |
|---|---|---|---|
| Devoted: both post and play every day | 87 | 6 | 44 |
| Typical: 4 days together, 2 days one of you, half the game cap | 46 | 11 | 83 |
| Casual: 2 days together, 2 days one of you, a quarter of the cap | 24 | 20 | 156 |

Assumptions (all in `economyModel.ts`, change them there): a furnished room is 12 items, there are 5 indoor rooms and 1 garden, and an item costs the current catalogue average (57 coins; garden 20% less). The room and item counts are guesses until the new areas exist, so re-run the model when #2 and #9 land.

Guardrails the tests enforce: a casual couple can furnish one room within three weeks, a devoted couple needs at least a month for the whole house, a typical couple at least two, and a casual couple at most about 200 days. Mini-games must stay below photo income for a typical couple. If you change prices or rewards and a guardrail fails, that is the model telling you the pace is off; retune rather than loosening the test.

## Pricing a new item

1. Pick the class: furniture, floor decor, rug, wall decor, food or egg (`priceClass` in `economy.ts`).
2. Price it inside that class's indoor band (`INDOOR_BANDS`). Bigger or more useful things go towards the top.
3. Garden items use the garden band, about 20% lower (`priceBand(entry, 'garden')`).
4. Run `npm test`. `tests/economy.test.ts` fails with the item name if it is outside its band. If a whole new kind of item truly needs a different band, change `economy.ts` deliberately and say why in the PR.
5. Run `npm run catalog:sync` to regenerate the SQL and the guide tables.

Wall and floor themes are free. New areas are free and unlocked; players pay for what goes in them. Egg price and odds are unchanged.
