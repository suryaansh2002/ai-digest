// Where each wall/floor lives in the LimeZu Room_Builder sheet (17 tiles per row, 16px tiles).
// Walls: cap row (ceiling trim), plain middle row, baseboard row. Floors: 3x2 repeating block.
export const SHEET_COLS = 17;
const frame = (col: number, row: number) => row * SHEET_COLS + col;

type WallTheme = { row: number };
type FloorTheme = { row: number };

// A wall pattern starts at `row`: cap = (8, row), middle = (5, row), baseboard = (8, row+1).
const WALLS: Record<string, WallTheme> = {
  wall_default: { row: 5 },
  wall_yellow: { row: 7 },
  wall_mint: { row: 9 },
  wall_wood: { row: 11 },
};
const FLOORS: Record<string, FloorTheme> = {
  floor_default: { row: 7 },
  floor_brick: { row: 5 },
  floor_teal: { row: 9 },
  floor_grey: { row: 11 },
  floor_wood: { row: 13 }, // the herringbone parquet block
};

/** Unknown keys fall back to the default so a bad value never breaks the room. */
export function wallFrame(key: string, x: number, y: number, wallRows: number) {
  const { row } = Object.hasOwn(WALLS, key) ? WALLS[key] : WALLS.wall_default;
  // Use the centre tile of each block (col 8 / col 5) so the wall tiles seamlessly sideways;
  // the block's outer columns carry a vertical border that would show as seams.
  void x;
  if (y === 0) return frame(8, row);
  if (y === wallRows - 1) return frame(8, row + 1);
  return frame(5, row);
}

export function floorFrame(key: string, x: number, y: number) {
  const { row } = Object.hasOwn(FLOORS, key) ? FLOORS[key] : FLOORS.floor_default;
  return frame(11 + (x % 3), row + (y % 2));
}
