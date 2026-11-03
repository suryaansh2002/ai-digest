import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { onSessionChange, useGames, type GameSession } from '../src/data/games';
import * as feedback from '../src/features/decorate/editStore';
import { TicTacToe } from '../src/features/games/TicTacToe';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { apiError, jsonResponse, mockHttp } from './support/http';

let home: ReturnType<typeof componentHome>;
const onExit = vi.fn();
const onNewRound = vi.fn();
const cells = (s: string) => [...s].map((c) => (c === 'X' || c === 'O' ? c : ''));

const round = (over: Partial<GameSession> = {}): GameSession => ({
  id: 'r1',
  room_id: home.room.id,
  game_key: 'tictactoe',
  seed: 1,
  status: 'active',
  state: {},
  turn_user: home.profile.id,
  winner: null,
  started_by: home.profile.id,
  created_at: '2026-10-31T10:00:00Z',
  expires_at: '2026-11-02T10:00:00Z',
  finished_at: null,
  ...over,
});
function play(session: GameSession) {
  useGames.setState({ sessions: [session] });
  return render(
    <TicTacToe
      session={session}
      me={home.profile.id}
      partnerName="Ben"
      onExit={onExit}
      onNewRound={onNewRound}
    />,
  );
}
const square = (n: number) => screen.getByRole('button', { name: new RegExp(`^Square ${n}\\b`) });
const status = () => screen.getByTestId('ttt-status').textContent;

beforeEach(() => {
  home = componentHome();
  onExit.mockClear();
  onNewRound.mockClear();
  useGames.setState({ sessions: [], scores: [], games: [], earnedToday: 0, loaded: true });
});

describe('the board', () => {
  it('starts empty, tells you it is your turn and that you are X (you started)', () => {
    play(round());
    expect(screen.getAllByRole('button', { name: /^Square \d, empty$/ })).toHaveLength(9);
    expect(status()).toBe('Your turn. You are X.');
  });

  it('makes your partner O when they started the round, and X moves first', () => {
    play(
      round({
        started_by: home.partner.id,
        turn_user: home.partner.id,
        state: { cells: cells('X........'), last: 0 },
      }),
    );
    expect(status()).toBe('Waiting for Ben to move. You are O.');
    expect(square(1)).toHaveAccessibleName('Square 1: X');
  });

  it('only lets you play an empty square on your turn, at least 56px', () => {
    play(round({ state: { cells: cells('X...O....') } }));
    expect(square(1)).toBeDisabled(); // taken
    expect(square(5)).toBeDisabled();
    expect(square(2)).toBeEnabled();
    expect(square(2).className).toContain('min-h-14');
  });

  it('is read-only while it is your partner’s turn', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => jsonResponse(round()));
    play(round({ turn_user: home.partner.id }));
    for (let n = 1; n <= 9; n++) expect(square(n)).toBeDisabled();
    await user.click(square(5));
    expect(calls).toHaveLength(0);
  });
});

describe('playing', () => {
  it('sends the move and shows the board the server returns, then waits for your partner', async () => {
    const user = userEvent.setup();
    const next = round({
      turn_user: home.partner.id,
      state: { cells: cells('....X....'), last: 4, last_by: home.profile.id, line: null },
    });
    const calls = mockHttp((c) =>
      c.url.pathname.endsWith('/ttt_move') ? jsonResponse(next) : jsonResponse([]),
    );
    play(round());
    await user.click(square(5));
    expect(calls[0].body).toEqual({ p_session: 'r1', p_cell: 4 });
    expect(await screen.findByRole('button', { name: 'Square 5: X' })).toBeInTheDocument();
    expect(status()).toBe('Waiting for Ben to move. You are X.');
  });

  it('shows your partner’s move the moment it arrives', () => {
    play(round({ turn_user: home.partner.id, state: { cells: cells('....X....') } }));
    act(() =>
      onSessionChange('UPDATE', {
        ...round(),
        turn_user: home.profile.id,
        state: { cells: cells('O...X....'), last: 0, last_by: home.partner.id, line: null },
      } as GameSession),
    );
    expect(square(1)).toHaveAccessibleName('Square 1: O');
    expect(status()).toBe('Your turn. You are X.');
  });

  it('says why a refused move was refused and leaves the board alone', async () => {
    const user = userEvent.setup();
    mockHttp(() => apiError('cell taken', 400));
    play(round());
    await user.click(square(1));
    expect(feedback.toast).toHaveBeenCalledWith('That square is already taken.');
    expect(square(1)).toHaveAccessibleName('Square 1, empty');
  });

  it('ignores a second tap while a move is on its way', async () => {
    const user = userEvent.setup();
    let release!: (r: Response) => void;
    const calls = mockHttp(() => new Promise<Response>((r) => (release = r)));
    play(round());
    await user.click(square(1));
    for (let n = 1; n <= 9; n++) expect(square(n)).toBeDisabled();
    await user.click(square(2));
    expect(calls).toHaveLength(1);
    await act(async () => release(jsonResponse(round({ turn_user: home.partner.id }))));
  });
});

describe('how a game ends', () => {
  it('shows a win with the line highlighted', () => {
    play(
      round({
        status: 'finished',
        winner: home.profile.id,
        turn_user: null,
        state: { cells: cells('X.O.XO..X'), line: [0, 4, 8], last: 8, last_by: home.profile.id },
      }),
    );
    expect(status()).toBe('You won!');
    for (const n of [1, 5, 9]) expect(square(n).className).toContain('bg-butter');
    expect(square(3).className).not.toContain('bg-butter');
  });

  it('shows a loss, a draw and an expired game', () => {
    const lost = play(
      round({
        status: 'finished',
        winner: home.partner.id,
        turn_user: null,
        state: { cells: cells('O.X.OX..O'), line: [0, 4, 8] },
      }),
    );
    expect(status()).toBe('Ben won.');
    lost.unmount();
    const draw = play(
      round({
        status: 'finished',
        winner: null,
        turn_user: null,
        state: { cells: cells('XOXXOOOXX') },
      }),
    );
    expect(status()).toBe("It's a draw.");
    draw.unmount();
    play(round({ status: 'expired', turn_user: null }));
    expect(status()).toBe('This game expired before it was finished.');
  });

  it('finds the winning line itself if the recorded one is missing', () => {
    play(
      round({
        status: 'finished',
        winner: home.profile.id,
        turn_user: null,
        state: { cells: cells('XXXOO....') },
      }),
    );
    for (const n of [1, 2, 3]) expect(square(n).className).toContain('bg-butter');
  });
});

describe('afterwards', () => {
  const finished = () =>
    round({
      status: 'finished',
      winner: home.profile.id,
      turn_user: null,
      state: { cells: cells('XXXOO....') },
    });

  it('starts a new game on Play again and switches to it', async () => {
    const user = userEvent.setup();
    const fresh = round({ id: 'r2', state: {} });
    mockHttp(() => jsonResponse(fresh));
    play(finished());
    await user.click(screen.getByRole('button', { name: 'Play again' }));
    expect(onNewRound).toHaveBeenCalledWith(expect.objectContaining({ id: 'r2' }));
  });

  it('says a new game needs a connection when offline', async () => {
    const user = userEvent.setup();
    useOnline.setState({ online: false });
    play(finished());
    await user.click(screen.getByRole('button', { name: 'Play again' }));
    expect(feedback.toast).toHaveBeenCalledWith('A new game needs a connection.');
    expect(onNewRound).not.toHaveBeenCalled();
  });

  it('offers Play again only when the game is over, and always a way back', async () => {
    const user = userEvent.setup();
    const live = play(round());
    expect(screen.queryByRole('button', { name: 'Play again' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Back to games' }));
    expect(onExit).toHaveBeenCalledOnce();
    live.unmount();
    play(finished());
    expect(screen.getByRole('button', { name: 'Play again' })).toBeInTheDocument();
  });
});
