import { useCallback, useEffect, useRef, useState } from 'react';
import { startRound, useGames, wordGuess, wordState, type WordProgress } from '../../data/games';
import {
  MAX_GUESSES,
  WORD_LENGTH,
  describeScore,
  isLetter,
  keyStates,
  loadValidWords,
  type Mark,
} from '../../game/wordGuess';
import { beginInteraction } from '../../lib/interaction';
import { playInteractionSound } from '../../lib/sound';
import { toast } from '../decorate/editStore';
import type { TurnPlayProps } from './registry';

const ROWS = ['qwertyuiop', 'asdfghjkl', 'zxcvbnm'];
// Colour plus a border style, so the three results never depend on colour alone.
const TILE: Record<Mark, string> = {
  g: 'bg-mint text-ink border-4 border-ink',
  y: 'bg-butter text-ink border-2 border-dashed border-ink',
  x: 'bg-dusk text-mist border-2 border-mist/40',
};
const NAME: Record<Mark, string> = {
  g: 'correct',
  y: 'in the word, elsewhere',
  x: 'not in the word',
};

/** Word guess: one shared secret word, six guesses each, fewer guesses wins. The server scores every guess. */
export function WordGuess({ session: opened, me, partnerName, onExit, onNewRound }: TurnPlayProps) {
  const session = useGames((s) => s.sessions.find((x) => x.id === opened.id)) ?? opened;
  const scores = useGames((s) => s.scores);
  const [progress, setProgress] = useState<WordProgress | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [typed, setTyped] = useState('');
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const checkWord = useRef<((word: string) => boolean) | null>(null);

  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let live = true;
    void (async () => {
      const [state, check] = await Promise.all([wordState(opened.id), loadValidWords()]);
      if (!live) return;
      checkWord.current = check;
      if ('error' in state) setLoadError(state.error);
      else setProgress(state);
    })();
    return () => {
      live = false;
    };
  }, [opened.id, attempt]);
  const retry = () => {
    setLoadError(null);
    setAttempt((n) => n + 1);
  };

  const over = progress?.over ?? false;
  const guesses = progress?.guesses ?? [];

  const submit = useCallback(async () => {
    if (!progress || progress.over || busy) return;
    if (typed.length < WORD_LENGTH || (checkWord.current && !checkWord.current(typed))) {
      playInteractionSound('action.reject');
      return setMessage(
        typed.length < WORD_LENGTH ? 'Not enough letters.' : "That's not in the word list.",
      );
    }
    setBusy(true);
    setMessage(null);
    const sound = beginInteraction();
    const result = await wordGuess(session, typed);
    setBusy(false);
    if ('error' in result) {
      sound('action.reject');
      return setMessage(result.error);
    }
    setTyped('');
    setProgress((p) => ({
      guesses: [...(p?.guesses ?? []), { guess: typed, pattern: result.pattern }],
      over: result.over,
      solved: result.solved,
      score: result.score,
      answer: result.answer,
    }));
    sound(
      result.awarded > 0
        ? 'game.reward'
        : !result.over
          ? 'game.move'
          : result.round_finished
            ? !result.winner
              ? 'game.draw'
              : result.winner === me
                ? 'game.win'
                : 'game.loss'
            : 'game.complete',
    );
  }, [progress, busy, typed, session, me]);

  const press = useCallback(
    (key: string) => {
      if (!progress || progress.over || busy) return;
      setMessage(null);
      if (key === 'Enter') void submit();
      else if (key === 'Backspace') setTyped((t) => t.slice(0, -1));
      else if (isLetter(key)) setTyped((t) => (t.length < WORD_LENGTH ? t + key.toLowerCase() : t));
    },
    [progress, busy, submit],
  );
  // A physical keyboard works too (and is the main way on a computer).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === 'Enter' || e.key === 'Backspace' || isLetter(e.key)) {
        e.preventDefault();
        press(e.key);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [press]);

  async function again() {
    setBusy(true);
    const round = await startRound(session.room_id, session.game_key);
    setBusy(false);
    if ('session' in round) onNewRound(round.session);
    else if ('error' in round) toast(round.error);
    else toast('A new word needs a connection.');
  }

  if (loadError)
    return (
      <div className="grid gap-3 text-center">
        <p role="alert">{loadError}</p>
        <div className="flex justify-center gap-2">
          <button type="button" className="pixel-btn" onClick={retry}>
            Try again
          </button>
          <button type="button" className="pixel-btn" onClick={onExit}>
            Back to games
          </button>
        </div>
      </div>
    );
  if (!progress) return <p className="text-center font-pixel">Loading...</p>;

  const states = keyStates(guesses);
  const partnerScore =
    scores.find((s) => s.session_id === session.id && s.user_id !== me)?.score ?? null;
  const partnerSummary = describeScore(partnerScore);
  const finished = session.status !== 'active';

  return (
    <div className="grid gap-3">
      <div className="mx-auto grid w-full max-w-xs gap-1" role="grid" aria-label="Your guesses">
        {Array.from({ length: MAX_GUESSES }, (_, row) => {
          const done = guesses[row];
          const current = !done && row === guesses.length && !over;
          const letters = done ? done.guess : current ? typed : '';
          return (
            <div key={row} className="grid grid-cols-5 gap-1" role="row">
              {Array.from({ length: WORD_LENGTH }, (_, col) => {
                const mark = done ? (done.pattern[col] as Mark) : null;
                const letter = letters[col] ?? '';
                return (
                  <span
                    key={col}
                    role="gridcell"
                    aria-label={
                      letter ? `${letter.toUpperCase()}${mark ? `, ${NAME[mark]}` : ''}` : 'empty'
                    }
                    className={`flex aspect-square items-center justify-center font-pixel text-2xl uppercase ${
                      mark
                        ? TILE[mark]
                        : letter
                          ? 'border-2 border-ink bg-white text-ink'
                          : 'border-2 border-mist/40 bg-dusk'
                    }`}
                  >
                    {letter}
                  </span>
                );
              })}
            </div>
          );
        })}
      </div>

      <p
        className="min-h-5 text-center text-sm"
        role="status"
        aria-live="polite"
        data-testid="word-message"
      >
        {message}
      </p>

      {over ? (
        <div className="pixel-panel space-y-2 p-3 text-center text-sm" data-testid="word-result">
          <p className="font-pixel text-lg">
            {progress.solved ? `You got it in ${progress.score}!` : 'Out of guesses.'}
          </p>
          <p>
            The word was <strong className="font-pixel uppercase">{progress.answer}</strong>.
          </p>
          {partnerSummary ? (
            <p>
              {partnerName} {partnerSummary}.{' '}
              {finished
                ? session.winner === me
                  ? 'You win the round!'
                  : session.winner
                    ? `${partnerName} wins the round.`
                    : "It's a tie."
                : ''}
            </p>
          ) : (
            <p>Waiting for {partnerName} to play.</p>
          )}
          <div className="flex flex-wrap justify-center gap-2">
            {finished && (
              <button
                type="button"
                className="pixel-btn"
                disabled={busy}
                onClick={() => void again()}
              >
                New word
              </button>
            )}
            <button type="button" className="pixel-btn" onClick={onExit}>
              Back to games
            </button>
          </div>
        </div>
      ) : (
        <div className="mx-auto grid w-full max-w-sm gap-1" aria-label="Keyboard">
          {ROWS.map((letters, r) => (
            <div key={letters} className="flex justify-center gap-1">
              {r === 2 && (
                <button
                  type="button"
                  className="pixel-btn min-w-14 px-1 text-xs"
                  disabled={busy}
                  onClick={() => press('Enter')}
                  aria-label="Enter"
                >
                  Enter
                </button>
              )}
              {[...letters].map((letter) => {
                const mark = states[letter];
                return (
                  <button
                    key={letter}
                    type="button"
                    className={`min-h-11 min-w-0 flex-1 touch-manipulation border-2 p-0 font-pixel text-base uppercase ${mark ? TILE[mark] : 'border-ink bg-mist text-ink'}`}
                    aria-label={mark ? `${letter}, ${NAME[mark]}` : letter}
                    disabled={busy}
                    onClick={() => press(letter)}
                  >
                    {letter}
                  </button>
                );
              })}
              {r === 2 && (
                <button
                  type="button"
                  className="pixel-btn min-w-14 px-1 text-xs"
                  disabled={busy}
                  onClick={() => press('Backspace')}
                  aria-label="Delete"
                >
                  Del
                </button>
              )}
            </div>
          ))}
          <button type="button" className="pixel-btn mt-1 justify-self-center" onClick={onExit}>
            Back to games
          </button>
        </div>
      )}
    </div>
  );
}
