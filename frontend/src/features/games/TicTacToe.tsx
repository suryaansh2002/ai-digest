import { useState } from 'react';
import { startRound, tttMove, useGames } from '../../data/games';
import { cellsOf, markFor, recordedLine, winningLine, type Mark } from '../../game/ticTacToe';
import { beginInteraction } from '../../lib/interaction';
import { toast } from '../decorate/editStore';
import type { TurnPlayProps } from './registry';

// Original 8x8 pixel art for the marks. '#' is a filled pixel.
const ART: Record<Mark, string[]> = {
  X: [
    '#......#',
    '.#....#.',
    '..#..#..',
    '...##...',
    '...##...',
    '..#..#..',
    '.#....#.',
    '#......#',
  ],
  O: [
    '..####..',
    '.######.',
    '##....##',
    '##....##',
    '##....##',
    '##....##',
    '.######.',
    '..####..',
  ],
};
// Colours come from the theme tokens; the letters X and O differ in shape too, so colour is never the only cue.
const TINT: Record<Mark, string> = { X: 'text-berry-strong', O: 'text-sky' };

function MarkArt({ mark }: { mark: Mark }) {
  return (
    <svg
      viewBox="0 0 8 8"
      className={`h-3/4 w-3/4 ${TINT[mark]}`}
      shapeRendering="crispEdges"
      fill="currentColor"
      aria-hidden
    >
      {ART[mark].flatMap((row, y) =>
        [...row].map((c, x) =>
          c === '#' ? <rect key={`${x}-${y}`} x={x} y={y} width={1} height={1} /> : null,
        ),
      )}
    </svg>
  );
}

/** Tic-tac-toe: take turns on your own time. The database checks every move and decides the result. */
export function TicTacToe({ session: opened, me, partnerName, onExit, onNewRound }: TurnPlayProps) {
  // The live copy of this round: your partner's moves arrive through realtime into the same store.
  const session = useGames((s) => s.sessions.find((x) => x.id === opened.id)) ?? opened;
  const [busy, setBusy] = useState(false);
  const cells = cellsOf(session.state);
  const mine = markFor(session.started_by, me);
  const active = session.status === 'active';
  const myTurn = active && session.turn_user === me;
  const line = recordedLine(session.state) ?? winningLine(cells);
  const lastMove = typeof session.state.last === 'number' ? session.state.last : -1;

  async function play(cell: number) {
    if (!myTurn || busy || cells[cell]) return;
    setBusy(true);
    const sound = beginInteraction();
    const result = await tttMove(session, cell);
    setBusy(false);
    if ('error' in result) {
      sound('action.reject');
      toast(result.error);
      return;
    }
    // ttt_move returns no awarded amount. A finished round is not evidence of coins.
    sound(
      result.session.status !== 'finished'
        ? 'game.move'
        : !result.session.winner
          ? 'game.draw'
          : result.session.winner === me
            ? 'game.win'
            : 'game.loss',
    );
  }

  async function again() {
    setBusy(true);
    const round = await startRound(session.room_id, session.game_key);
    setBusy(false);
    if ('session' in round) onNewRound(round.session);
    else if ('error' in round) toast(round.error);
    else toast('A new game needs a connection.');
  }

  const status = !active
    ? session.status === 'expired'
      ? 'This game expired before it was finished.'
      : session.winner === me
        ? 'You won!'
        : session.winner
          ? `${partnerName} won.`
          : "It's a draw."
    : myTurn
      ? `Your turn. You are ${mine}.`
      : `Waiting for ${partnerName} to move. You are ${mine}.`;

  return (
    <div className="grid gap-3">
      <p
        className="text-center font-pixel text-lg"
        role="status"
        aria-live="polite"
        data-testid="ttt-status"
      >
        {status}
      </p>
      <div
        className="mx-auto grid w-full max-w-xs grid-cols-3 gap-2"
        role="group"
        aria-label="Tic-tac-toe board"
      >
        {cells.map((value, i) => {
          const inLine = line?.includes(i) ?? false;
          const playable = myTurn && !value && !busy;
          return (
            <button
              key={i}
              type="button"
              disabled={!playable}
              aria-label={value ? `Square ${i + 1}: ${value}` : `Square ${i + 1}, empty`}
              onClick={() => void play(i)}
              className={`flex aspect-square min-h-14 touch-manipulation items-center justify-center border-2 border-ink p-0 ${
                inLine ? 'bg-butter' : 'bg-mist'
              } ${i === lastMove && !inLine ? 'outline outline-2 outline-offset-[-4px] outline-berry' : ''} ${playable ? 'cursor-pointer' : ''}`}
            >
              {value ? <MarkArt mark={value} /> : null}
            </button>
          );
        })}
      </div>
      <div className="flex flex-wrap justify-center gap-2">
        {!active && (
          <button type="button" className="pixel-btn" disabled={busy} onClick={() => void again()}>
            Play again
          </button>
        )}
        <button type="button" className="pixel-btn" onClick={onExit}>
          Back to games
        </button>
      </div>
    </div>
  );
}
