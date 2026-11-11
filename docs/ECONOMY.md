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
| Mini-games (Memory match, Tic-tac-toe, Word guess) | 5 a round you play, win or lose, at most 20 a day per person |

Rewards are paid by database functions, so changing one is a migration plus an update to `quest_rewards_test.sql`. `tests/economy.test.ts` fails if `economy.ts` and the migrations disagree, including the mini-game amounts in `award_game_coins`.

## What a couple earns (model output)

| Couple | Coins a day | Days to furnish one room | Days to furnish the whole house | Days to own the whole catalogue |
|---|---|---|---|---|
| Devoted: both post and play every day | 87 | 6 | 43 | 93 |
| Typical: 4 days together, 2 days one of you, half the game cap | 46 | 11 | 82 | 177 |
| Casual: 2 days together, 2 days one of you, a quarter of the cap | 24 | 20 | 154 | 332 |

Assumptions (all in `economyModel.ts`, change them there): a furnished room is 12 items, there are 5 indoor rooms and 1 garden, and an item costs the current catalogue average (57 coins; garden 20% less). "Whole catalogue" is the cost of every purchasable furniture and decor item today (146 items, 8,255 coins).

### Checked against the real catalogue (3 November 2026, after the room art in #49)

The model's price assumption was checked against all 146 placeable items: the average is 56.5 coins, against the 57 the model uses.

| Class | Items | Cheapest | Median | Average | Dearest |
|---|---|---|---|---|---|
| Furniture | 85 | 15 | 70 | 73 | 180 |
| Floor decor | 16 | 20 | 30 | 30 | 45 |
| Rugs | 14 | 25 | 40 | 36 | 60 |
| Wall decor | 31 | 25 | 30 | 34 | 60 |
| Food | 4 | 5 | 8 | 7.5 | 12 |

A realistic room (seven pieces of furniture, three wall decor, two floor decor or rugs) comes to about 680 coins, the same as the model's 12 items at 57. A test keeps it within 15% of the model, so a change to the catalogue that drifts the cost tells you to retune. The garden (#9) and the extra property types (#27) do not exist yet, so the room and garden counts are still assumptions.

Mini-games supply about 46% of a devoted couple's income at the cap, so the cap should stay at 20 a day each. Raise it only together with prices.

Guardrails the tests enforce: a casual couple can furnish one room within three weeks, a devoted couple needs at least a month for the whole house, a typical couple at least two, and a casual couple at most about 200 days. Mini-games must stay below photo income for a typical couple, and owning the whole catalogue takes a devoted couple at least two months, a typical couple at least four, and a casual couple at most about fifteen months. If you change prices or rewards and a guardrail fails, that is the model telling you the pace is off; retune rather than loosening the test.

## Selling furniture back (issue #89)

Stored furniture and decor can be sold back through `sell_item`. The refund is the price **paid** (recorded per
item in `purchase_price`, so later catalogue price changes do not alter it): the full price in the first week
after buying, then 1 coin less for every further full week owned, but never less than half of what was paid
(rounded up, in the player's favour).

- **No coin source:** you can never get back more than you paid, so buying and selling cannot make coins. The
  Walls, floors, food and eggs are not sold back. The four free starter pieces (Cozy bed 70, Little sofa 60, Small table 40,
  Leafy plant 20, also now for sale in the Shop) have `purchase_price` 0 and sell for their **full Shop price**, a fixed
  refund with no depreciation (issue #95). That is a one-off 190 coins per house at most, from pieces that were free, and
  it is the owner's decision; it can be changed in `sell_item`.
- **A cost of changing your mind:** none in the first week, then a small and growing one that stops at half the price. Prices were set before
  this, so the earn-and-spend model above is unchanged: selling only returns spent coins.
- **Atomic:** the item is removed and the coins added in one step under the usual house-then-item lock order, so
  two people selling the same piece, or a retried request, pay out once.

## Pricing a new item

1. Pick the class: furniture, floor decor, rug, wall decor, food or egg (`priceClass` in `economy.ts`).
2. Price it inside that class's indoor band (`INDOOR_BANDS`). Bigger or more useful things go towards the top.
3. Garden items use the garden band, about 20% lower (`priceBand(entry, 'garden')`).
4. Run `npm test`. `tests/economy.test.ts` fails with the item name if it is outside its band. If a whole new kind of item truly needs a different band, change `economy.ts` deliberately and say why in the PR.
5. Run `npm run catalog:sync` to regenerate the SQL and the guide tables.

Wall and floor themes are free. New areas are free and unlocked; players pay for what goes in them. Egg price and odds are unchanged.
