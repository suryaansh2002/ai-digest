import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  WIN_LINES,
  cellsOf,
  emptyBoard,
  isFull,
  markFor,
  recordedLine,
  winningLine,
  type Cells,
} from '../src/game/ticTacToe';

const board = (s: string): Cells =>
  [...s.replaceAll('.', ' ')].map((c) => (c === 'X' || c === 'O' ? c : '')) as Cells;

describe('the rules', () => {
  it('has the eight lines, each three different squares', () => {
    expect(WIN_LINES).toHaveLength(8);
    for (const line of WIN_LINES) expect(new Set(line).size).toBe(3);
  });

  it('finds every winning line for either mark', () => {
    for (const mark of ['X', 'O'] as const)
      for (const line of WIN_LINES) {
        const cells = emptyBoard();
        for (const i of line) cells[i] = mark;
        expect(winningLine(cells)).toEqual(line);
      }
  });

  it('does not call two in a row, or a mixed line, a win', () => {
    expect(winningLine(emptyBoard())).toBeNull();
    expect(winningLine(board('XX.......'))).toBeNull();
    expect(winningLine(board('XOX......'))).toBeNull();
    expect(winningLine(board('XOXOXOOXO'))).toBeNull();
  });

  it('knows when the board is full', () => {
    expect(isFull(emptyBoard())).toBe(false);
    expect(isFull(board('XOXOXOOXO'))).toBe(true);
    expect(isFull(board('XOXOXOOX.'))).toBe(false);
  });

  it('makes the person who started X, and their partner O', () => {
    expect(markFor('a', 'a')).toBe('X');
    expect(markFor('a', 'b')).toBe('O');
  });
});

describe('reading what the database recorded', () => {
  it('reads a board, and tolerates a round with no moves or odd data', () => {
    expect(cellsOf({ cells: ['X', '', 'O', '', '', '', '', '', ''] })).toEqual([
      'X',
      '',
      'O',
      '',
      '',
      '',
      '',
      '',
      '',
    ]);
    expect(cellsOf({})).toEqual(emptyBoard());
    expect(cellsOf(null)).toEqual(emptyBoard());
    expect(cellsOf({ cells: ['X'] })).toEqual(emptyBoard());
    expect(cellsOf({ cells: Array(9).fill('Z') })).toEqual(emptyBoard());
  });

  it('reads the recorded winning line only when it is well formed', () => {
    expect(recordedLine({ line: [2, 4, 6] })).toEqual([2, 4, 6]);
    expect(recordedLine({ line: null })).toBeNull();
    expect(recordedLine({ line: [1, 2] })).toBeNull();
    expect(recordedLine({ line: [1, 2, 9] })).toBeNull();
    expect(recordedLine({})).toBeNull();
  });
});

describe('agreement with the database', () => {
  it('uses the same eight lines as ttt_move', () => {
    const sql = readFileSync(
      resolve(process.cwd(), '../backend/supabase/migrations/0018_tictactoe.sql'),
      'utf8',
    );
    const declared = /v_lines int\[\] := array\[(.*?)\];/s.exec(sql)?.[1];
    expect(declared).toBeTruthy();
    const lines = [...declared!.matchAll(/array\[(\d),\s*(\d),\s*(\d)\]/g)].map((m) => [
      Number(m[1]),
      Number(m[2]),
      Number(m[3]),
    ]);
    expect(lines).toEqual(WIN_LINES.map((l) => [...l]));
  });
});
