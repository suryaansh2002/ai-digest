// Tic-tac-toe rules for drawing the board. The database is the referee (ttt_move in migration 0018); this
// only reads what it recorded. tests/tic-tac-toe.test.ts keeps WIN_LINES identical to the SQL.

export type Mark = 'X' | 'O';
export type Cells = (Mark | '')[];

export const WIN_LINES: readonly (readonly [number, number, number])[] = [
  [0, 1, 2],
  [3, 4, 5],
  [6, 7, 8],
  [0, 3, 6],
  [1, 4, 7],
  [2, 5, 8],
  [0, 4, 8],
  [2, 4, 6],
];

export const emptyBoard = (): Cells => Array<Mark | ''>(9).fill('');

/** The cells of a round's board, tolerating a round that has no move yet (state is {}) or odd data. */
export function cellsOf(state: Record<string, unknown> | null | undefined): Cells {
  const raw = state?.cells;
  if (!Array.isArray(raw) || raw.length !== 9) return emptyBoard();
  return raw.map((c) => (c === 'X' || c === 'O' ? c : '')) as Cells;
}

/** The winning three cells if there are any, found from the cells themselves. */
export function winningLine(cells: Cells): readonly [number, number, number] | null {
  return WIN_LINES.find(([a, b, c]) => cells[a] && cells[a] === cells[b] && cells[a] === cells[c]) ?? null;
}

export const isFull = (cells: Cells) => cells.every(Boolean);

/** The person who started the round is X and moves first; their partner is O. */
export const markFor = (startedBy: string, userId: string): Mark => (userId === startedBy ? 'X' : 'O');

/** The line the database recorded for a win, if it is well formed. */
export function recordedLine(state: Record<string, unknown> | null | undefined): readonly number[] | null {
  const line = state?.line;
  return Array.isArray(line) && line.length === 3 && line.every((n) => Number.isInteger(n) && n >= 0 && n <= 8) ? (line as number[]) : null;
}
