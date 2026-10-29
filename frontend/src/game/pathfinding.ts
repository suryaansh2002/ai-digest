import EasyStar from 'easystarjs';
import { isWalkable, type Tile } from './grid';

/** A* over the walkable grid (no diagonals, so avatars never cut furniture corners). Returns null if unreachable. */
export function findPath(grid: number[][], from: Tile, to: Tile): Tile[] | null {
  if (!isWalkable(grid, to.x, to.y)) return null;
  const finder = new EasyStar.js();
  finder.enableSync();
  finder.setGrid(grid);
  finder.setAcceptableTiles([0]);
  let result: Tile[] | null = null;
  finder.findPath(from.x, from.y, to.x, to.y, (path) => {
    result = path;
  });
  finder.calculate();
  return result;
}
