import type { ComponentType } from 'react';
import type { GameSession } from '../../data/games';
import { MemoryMatch } from './MemoryMatch';
import { TicTacToe } from './TicTacToe';
import { WordGuess } from './WordGuess';

type Base = {
  /** Matches games.key in the database. */
  key: string;
  name: string;
  blurb: string;
};

/** Score games: you play on your own time on the shared seed, then report one number. */
export type ScorePlayProps = {
  seed: number;
  /** True when there is no connection: nothing is recorded and no coins are paid. */
  practice: boolean;
  onFinish: (score: number, details?: Record<string, unknown>) => void;
  onExit: () => void;
};
export type ScoreGame = Base & { kind: 'score'; Play: ComponentType<ScorePlayProps> };

/** Turn games keep their board in the session; the module makes its own moves through its own functions. */
export type TurnPlayProps = {
  session: GameSession;
  me: string;
  partnerName: string;
  onExit: () => void;
  /** Switches to a fresh round (a rematch, or the next word) without going back to the list. */
  onNewRound: (session: GameSession) => void;
};
export type TurnGame = Base & {
  kind: 'turn';
  /** True when you take turns (the list shows whose move it is); false for games both play on their own. */
  turnBased: boolean;
  Play: ComponentType<TurnPlayProps>;
};

export type GameModule = ScoreGame | TurnGame;

/** Every game that ships. Each game adds itself here (and gets a row in the games table by migration). */
export const GAME_MODULES: GameModule[] = [
  {
    key: 'memory_match',
    name: 'Memory match',
    blurb: 'Flip two cards at a time and find all eight pairs in the fewest moves.',
    kind: 'score',
    Play: MemoryMatch,
  },
  {
    key: 'tictactoe',
    name: 'Tic-tac-toe',
    blurb: 'Take turns on your own time. Three in a row wins.',
    kind: 'turn',
    turnBased: true,
    Play: TicTacToe,
  },
  {
    key: 'word_guess',
    name: 'Word guess',
    blurb: 'Find the secret five-letter word in six guesses. Fewer guesses wins.',
    kind: 'turn',
    turnBased: false,
    Play: WordGuess,
  },
];
