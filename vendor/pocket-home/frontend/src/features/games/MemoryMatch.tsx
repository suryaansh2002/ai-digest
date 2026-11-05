import { useEffect, useRef, useState } from 'react';
import {
  CARDS,
  FACE_NAMES,
  PAIRS,
  flip,
  isDone,
  newGame,
  pairsFound,
  scoreOf,
  settle,
  showingMismatch,
  type FaceName,
} from '../../game/memoryMatch';
import type { ScorePlayProps } from './registry';
import { playInteractionSound } from '../../lib/sound';

// Original 8x8 pixel art made for this project (no pack, no licence to track). '#' is a filled pixel.
const ART: Record<FaceName, string[]> = {
  heart: [
    '.##..##.',
    '########',
    '########',
    '########',
    '.######.',
    '..####..',
    '...##...',
    '........',
  ],
  star: [
    '...##...',
    '...##...',
    '########',
    '.######.',
    '..####..',
    '.##..##.',
    '.#....#.',
    '........',
  ],
  moon: [
    '..####..',
    '.###....',
    '###.....',
    '###.....',
    '###.....',
    '.###....',
    '..####..',
    '........',
  ],
  sun: [
    '.#.##.#.',
    '..####..',
    '#.####.#',
    '.######.',
    '.######.',
    '#.####.#',
    '..####..',
    '.#.##.#.',
  ],
  leaf: [
    '......##',
    '....####',
    '..######',
    '.#######',
    '.######.',
    '.#####..',
    '##.###..',
    '#...#...',
  ],
  drop: [
    '...##...',
    '...##...',
    '..####..',
    '..####..',
    '.######.',
    '.######.',
    '.######.',
    '..####..',
  ],
  bolt: [
    '...###..',
    '..###...',
    '.###....',
    '.######.',
    '...###..',
    '..##....',
    '.##.....',
    '.#......',
  ],
  mushroom: [
    '..####..',
    '.######.',
    '########',
    '#.####.#',
    '########',
    '...##...',
    '...##...',
    '..####..',
  ],
};
// Colours come from the theme tokens. Shapes differ as well, so the pairs never depend on colour alone.
const TINT: Record<FaceName, string> = {
  heart: 'text-blush',
  star: 'text-butter',
  moon: 'text-sky',
  sun: 'text-berry',
  leaf: 'text-mint',
  drop: 'text-sky',
  bolt: 'text-butter',
  mushroom: 'text-blush',
};
const LABEL: Record<FaceName, string> = {
  heart: 'heart',
  star: 'star',
  moon: 'moon',
  sun: 'sun',
  leaf: 'leaf',
  drop: 'drop',
  bolt: 'bolt',
  mushroom: 'mushroom',
};

function Face({ name }: { name: FaceName }) {
  return (
    <svg
      viewBox="0 0 8 8"
      className={`h-3/4 w-3/4 ${TINT[name]}`}
      shapeRendering="crispEdges"
      fill="currentColor"
      aria-hidden
    >
      {ART[name].flatMap((row, y) =>
        [...row].map((c, x) =>
          c === '#' ? <rect key={`${x}-${y}`} x={x} y={y} width={1} height={1} /> : null,
        ),
      )}
    </svg>
  );
}

/** How long a wrong pair stays face up before turning back. */
export const MISMATCH_MS = 800;
/** A beat after the last pair so the finished board is seen before the result appears. */
export const FINISH_MS = 700;

export function MemoryMatch({ seed, practice, onFinish, onExit }: ScorePlayProps) {
  const [game, setGame] = useState(() => newGame(seed));
  const startedAt = useRef<number | null>(null);
  const fired = useRef(false);
  // The parent passes a new callback on every render; keep the latest without restarting the finish timer.
  const finish = useRef(onFinish);
  useEffect(() => {
    finish.current = onFinish;
  });

  useEffect(() => {
    if (!showingMismatch(game)) return;
    const timer = setTimeout(() => setGame(settle), MISMATCH_MS);
    return () => clearTimeout(timer);
  }, [game]);

  useEffect(() => {
    if (!isDone(game)) return;
    const timer = setTimeout(() => {
      if (fired.current) return; // the result is reported once, however often the parent re-renders
      fired.current = true;
      const seconds = Math.max(
        1,
        Math.round((Date.now() - (startedAt.current ?? Date.now())) / 1000),
      );
      finish.current(scoreOf(game), { moves: game.moves, seconds });
    }, FINISH_MS);
    return () => clearTimeout(timer);
  }, [game]);

  function tap(index: number) {
    startedAt.current ??= Date.now();
    const next = flip(game, index);
    if (next === game) return;
    playInteractionSound(
      next.moves === game.moves
        ? 'game.card'
        : showingMismatch(next)
          ? 'game.mismatch'
          : 'game.match',
    );
    setGame(next);
  }

  return (
    <div className="grid gap-3">
      <div className="flex items-center justify-between text-sm">
        <span>
          Moves:{' '}
          <strong className="font-pixel text-base" data-testid="mm-moves">
            {game.moves}
          </strong>
        </span>
        <span>
          Pairs:{' '}
          <strong className="font-pixel text-base" data-testid="mm-pairs">
            {pairsFound(game)}
          </strong>{' '}
          of {PAIRS}
        </span>
      </div>
      {practice && (
        <p className="text-xs opacity-80">
          Practice round: you&apos;re offline, so this won&apos;t be recorded.
        </p>
      )}
      <div className="mx-auto grid w-full max-w-xs grid-cols-4 gap-2">
        {Array.from({ length: CARDS }, (_, i) => {
          const up = game.flipped.includes(i) || game.matched[i];
          const name = FACE_NAMES[game.board[i]];
          return (
            <button
              key={i}
              type="button"
              className={`pixel-btn flex aspect-square min-h-11 touch-manipulation items-center justify-center p-0 ${up ? 'bg-mist' : ''}`}
              disabled={game.matched[i]}
              aria-label={up ? `Card ${i + 1}: ${LABEL[name]}` : `Card ${i + 1}, face down`}
              onClick={() => tap(i)}
            >
              {up ? (
                <Face name={name} />
              ) : (
                <span className="font-pixel text-xl" aria-hidden>
                  ?
                </span>
              )}
            </button>
          );
        })}
      </div>
      <button type="button" className="pixel-btn justify-self-center" onClick={onExit}>
        Leave game
      </button>
    </div>
  );
}
