import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { FINISH_MS, MISMATCH_MS, MemoryMatch } from '../src/features/games/MemoryMatch';
import { FACE_NAMES, PAIRS, makeBoard } from '../src/game/memoryMatch';

const SEED = 4242;
const board = makeBoard(SEED);
const pairs = Array.from({ length: PAIRS }, (_, face) =>
  board.flatMap((f, i) => (f === face ? [i] : [])),
);
const wrongPair = [0, board.findIndex((f) => f !== board[0])];

const card = (index: number) =>
  screen.getByRole('button', { name: new RegExp(`^Card ${index + 1}\\b`) });
const tap = (index: number) => fireEvent.click(card(index));
const moves = () => screen.getByTestId('mm-moves').textContent;
const found = () => screen.getByTestId('mm-pairs').textContent;

function setup(over: Partial<React.ComponentProps<typeof MemoryMatch>> = {}) {
  const onFinish = vi.fn();
  const onExit = vi.fn();
  const view = render(
    <MemoryMatch seed={SEED} practice={false} onFinish={onFinish} onExit={onExit} {...over} />,
  );
  return { onFinish, onExit, view };
}
const playAll = () => pairs.forEach(([a, b]) => (tap(a), tap(b)));

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe('memory match board', () => {
  it('shows sixteen face-down cards, at least 44px to tap, and no score yet', () => {
    setup();
    expect(screen.getAllByRole('button', { name: /^Card \d+, face down$/ })).toHaveLength(16);
    expect(moves()).toBe('0');
    expect(found()).toBe('0');
    expect(card(0).className).toContain('min-h-11');
  });

  it('turns a card up with its face and keeps the name for screen readers', () => {
    setup();
    tap(0);
    expect(card(0)).toHaveAccessibleName(`Card 1: ${FACE_NAMES[board[0]]}`);
    expect(card(1)).toHaveAccessibleName('Card 2, face down');
    expect(moves()).toBe('0');
  });

  it('keeps a matching pair up, disabled, and counts one move', () => {
    setup();
    tap(pairs[0][0]);
    tap(pairs[0][1]);
    expect(moves()).toBe('1');
    expect(found()).toBe('1');
    expect(card(pairs[0][0])).toBeDisabled();
    expect(card(pairs[0][1])).toBeDisabled();
  });

  it('shows a wrong pair, ignores taps meanwhile, then turns it back after the delay', () => {
    setup();
    const [a, b] = wrongPair;
    tap(a);
    tap(b);
    expect(moves()).toBe('1');
    expect(card(a)).toHaveAccessibleName(/: /);
    const third = board.findIndex((_, i) => i !== a && i !== b);
    tap(third);
    expect(card(third)).toHaveAccessibleName(/face down/);
    act(() => void vi.advanceTimersByTime(MISMATCH_MS - 1));
    expect(card(a)).toHaveAccessibleName(/: /);
    act(() => void vi.advanceTimersByTime(1));
    expect(card(a)).toHaveAccessibleName(/face down/);
    expect(card(b)).toHaveAccessibleName(/face down/);
    expect(moves()).toBe('1');
  });

  it('says so when it is a practice round', () => {
    setup({ practice: true });
    expect(screen.getByText(/Practice round/)).toBeInTheDocument();
  });

  it('lets you leave the game', () => {
    const { onExit } = setup();
    fireEvent.click(screen.getByRole('button', { name: 'Leave game' }));
    expect(onExit).toHaveBeenCalledOnce();
  });
});

describe('finishing', () => {
  it('reports the moves as the score once, after a short beat', () => {
    const { onFinish } = setup();
    vi.setSystemTime(new Date('2026-11-01T12:00:00Z'));
    tap(pairs[0][0]);
    vi.setSystemTime(new Date('2026-11-01T12:00:42Z'));
    tap(pairs[0][1]);
    pairs.slice(1).forEach(([a, b]) => (tap(a), tap(b)));
    expect(found()).toBe(String(PAIRS));
    expect(onFinish).not.toHaveBeenCalled();
    act(() => void vi.advanceTimersByTime(FINISH_MS));
    expect(onFinish).toHaveBeenCalledExactlyOnceWith(PAIRS, {
      moves: PAIRS,
      seconds: expect.any(Number),
    });
  });

  it('counts wrong guesses in the score', () => {
    const { onFinish } = setup();
    const [a, b] = wrongPair;
    for (let i = 0; i < 2; i++) {
      tap(a);
      tap(b);
      act(() => void vi.advanceTimersByTime(MISMATCH_MS));
    }
    playAll();
    act(() => void vi.advanceTimersByTime(FINISH_MS));
    expect(onFinish).toHaveBeenCalledExactlyOnceWith(
      PAIRS + 2,
      expect.objectContaining({ moves: PAIRS + 2 }),
    );
  });

  it('reports only once even if the screen re-renders with a new callback while the score is sent', () => {
    const first = vi.fn();
    const { view } = setup({ onFinish: first });
    playAll();
    act(() => void vi.advanceTimersByTime(FINISH_MS));
    expect(first).toHaveBeenCalledOnce();
    const second = vi.fn();
    view.rerender(
      <MemoryMatch seed={SEED} practice={false} onFinish={second} onExit={() => undefined} />,
    );
    act(() => void vi.advanceTimersByTime(FINISH_MS * 3));
    expect(first).toHaveBeenCalledOnce();
    expect(second).not.toHaveBeenCalled();
  });

  it('does not report if the game is left before the beat ends', () => {
    const { onFinish, view } = setup();
    playAll();
    view.unmount();
    act(() => void vi.advanceTimersByTime(FINISH_MS * 2));
    expect(onFinish).not.toHaveBeenCalled();
  });
});
