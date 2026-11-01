import { ROOM_COLS, ROOM_ROWS, TILE_SIZE, WALL_ROWS } from './config';

export type Tile = { x: number; y: number };

/** 0 = walkable, 1 = blocked. Wall rows are always blocked; `blocked` holds extra tiles (furniture). */
export function buildWalkGrid(
  cols = ROOM_COLS,
  rows = ROOM_ROWS,
  wallRows = WALL_ROWS,
  blocked: Tile[] = [],
): number[][] {
  const grid = Array.from({ length: rows }, (_, y) =>
    Array.from({ length: cols }, () => (y < wallRows ? 1 : 0)),
  );
  for (const t of blocked) if (inBounds(grid, t.x, t.y)) grid[t.y][t.x] = 1;
  return grid;
}

export function inBounds(grid: number[][], x: number, y: number) {
  return y >= 0 && y < grid.length && x >= 0 && x < grid[0].length;
}

export function isWalkable(grid: number[][], x: number, y: number) {
  return inBounds(grid, x, y) && grid[y][x] === 0;
}

/** Avatars are positioned at the centre of the tile they stand on. */
export const tileCentre = (t: Tile) => ({
  x: t.x * TILE_SIZE + TILE_SIZE / 2,
  y: t.y * TILE_SIZE + TILE_SIZE / 2,
});
export const pxToTile = (x: number, y: number): Tile => ({
  x: Math.floor(x / TILE_SIZE),
  y: Math.floor(y / TILE_SIZE),
});
