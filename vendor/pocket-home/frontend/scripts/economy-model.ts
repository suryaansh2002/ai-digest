// Prints the economy model: income per day by couple type, and days to furnish a room and the house.
// Run: npm run economy
import {
  averageItemPrice,
  catalogueCost,
  dailyIncome,
  daysToAfford,
  furnishingCost,
  HOUSE,
  SCENARIOS,
} from '../src/game/economyModel';

const cost = furnishingCost();
console.log(
  `Average item ${averageItemPrice().toFixed(0)} coins; one room (${HOUSE.itemsPerRoom} items) ${cost.oneRoom.toFixed(0)}; ` +
    `whole house (${HOUSE.indoorRooms} rooms + garden) ${cost.wholeHouse.toFixed(0)}\n`,
);
const all = catalogueCost();
console.log(`Whole catalogue: ${all.items} placeable items, ${all.coins} coins\n`);
console.log(
  'Couple'.padEnd(48),
  'coins/day',
  ' (photos + streak + games)',
  ' days: one room / house / everything',
);
for (const s of SCENARIOS) {
  const i = dailyIncome(s);
  console.log(
    s.name.padEnd(48),
    i.total.toFixed(1).padStart(9),
    `  (${i.photos.toFixed(1)} + ${i.streak.toFixed(1)} + ${i.minigames.toFixed(1)})`.padEnd(26),
    `${daysToAfford(cost.oneRoom, i.total)} / ${daysToAfford(cost.wholeHouse, i.total)} / ${daysToAfford(all.coins, i.total)}`,
  );
}
