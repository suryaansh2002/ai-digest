import { act, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';
import { TicTacToe } from '../src/features/games/TicTacToe';
import { WordGuess } from '../src/features/games/WordGuess';
import { MemoryMatch } from '../src/features/games/MemoryMatch';
import { CoinCounter } from '../src/ui/CoinCounter';
import { BottomSheet } from '../src/ui/BottomSheet';
import { onSessionChange, type GameSession } from '../src/data/games';
import { usePets } from '../src/data/pets';
import { openPet } from '../src/features/pets/petUi';
import { newGame } from '../src/game/memoryMatch';
import { beginInteraction } from '../src/lib/interaction';
import * as sound from '../src/lib/sound';
import { componentHome } from './support/components';
import { makePet } from './fixtures/data';
import { jsonResponse, mockHttp } from './support/http';

let home: ReturnType<typeof componentHome>;
const session = (): GameSession => ({
  id: 'round',
  room_id: home.room.id,
  game_key: 'tictactoe',
  seed: 1,
  status: 'active',
  state: {},
  winner: null,
  turn_user: home.profile.id,
  started_by: home.profile.id,
  created_at: '2026-11-04T00:00:00Z',
  expires_at: '2026-11-05T00:00:00Z',
  finished_at: null,
});
beforeEach(() => {
  home = componentHome();
  vi.spyOn(sound, 'playInteractionSound').mockReturnValue(true);
});
const cues = () => vi.mocked(sound.playInteractionSound).mock.calls.map(([cue]) => cue);

it.each(['active', 'win', 'draw', 'loss'] as const)(
  'tic-tac-toe confirms %s without inventing a reward from finished status',
  async (outcome) => {
    const current = session();
    const next = {
      ...current,
      status: outcome === 'active' ? 'active' : 'finished',
      winner: outcome === 'win' ? home.profile.id : outcome === 'loss' ? home.partner.id : null,
    };
    mockHttp(({ url }) => jsonResponse(url.pathname.endsWith('/ttt_move') ? next : []));
    render(
      <TicTacToe
        session={current}
        me={home.profile.id}
        partnerName="Ben"
        onExit={() => undefined}
        onNewRound={() => undefined}
      />,
    );
    await userEvent.setup().click(screen.getByRole('button', { name: 'Square 1, empty' }));
    expect(cues()).toEqual([outcome === 'active' ? 'game.move' : `game.${outcome}`]);
    act(() => onSessionChange('UPDATE', { ...current, ...next } as GameSession));
    expect(cues()).toHaveLength(1);
  },
);

it.each([
  [{ over: true, solved: true, awarded: 0, round_finished: false }, 'game.complete'],
  [{ over: true, solved: true, awarded: 5, round_finished: false }, 'game.reward'],
  [{ over: true, solved: false, awarded: 0, round_finished: true, winner: null }, 'game.draw'],
  [{ over: false, solved: false, awarded: 0, round_finished: false }, 'game.move'],
] as const)('word result %j produces one accurate cue: %s', async (result, expected) => {
  const current = { ...session(), game_key: 'word_guess' };
  mockHttp(({ url }) =>
    jsonResponse(
      url.pathname.endsWith('/word_state')
        ? { guesses: [], over: false, solved: false, score: null, answer: null }
        : url.pathname.endsWith('/word_guess')
          ? { n: 1, pattern: 'ggggg', score: 1, answer: 'apple', winner: null, ...result }
          : [],
    ),
  );
  render(
    <WordGuess
      session={current}
      me={home.profile.id}
      partnerName="Ben"
      onExit={() => undefined}
      onNewRound={() => undefined}
    />,
  );
  await screen.findByRole('grid', { name: 'Your guesses' });
  const user = userEvent.setup();
  await user.keyboard('apple');
  expect(cues()).toEqual([]); // letters are deliberately silent
  await user.keyboard('{Enter}');
  expect(cues()).toEqual([expected]);
});

it('memory cards sound only for accepted transitions, with distinct match and mismatch cues', () => {
  render(<MemoryMatch seed={1} practice onFinish={() => undefined} onExit={() => undefined} />);
  const board = newGame(1).board;
  const matching = board.findIndex((face, i) => i > 0 && face === board[0]);
  const card = (index: number) =>
    screen.getByRole('button', { name: new RegExp(`^Card ${index + 1}\\b`) });
  fireEvent.click(card(0));
  fireEvent.click(card(0));
  fireEvent.click(card(matching));
  const remaining = board
    .map((face, index) => ({ face, index }))
    .filter(({ index }) => index !== 0 && index !== matching);
  fireEvent.click(card(remaining[0].index));
  fireEvent.click(card(remaining.find(({ face }) => face !== remaining[0].face)!.index));
  fireEvent.click(card(remaining[0].index));
  expect(cues()).toEqual(['game.card', 'game.match', 'game.card', 'game.mismatch']);
});

it('wallet changes and rerenders are visual only, including partner rewards', () => {
  const view = render(<CoinCounter coins={200} streak={0} />);
  view.rerender(<CoinCounter coins={210} streak={1} />);
  expect(screen.getByText('+10')).toBeVisible();
  expect(cues()).toEqual([]);
  expect(sound.playSound).not.toHaveBeenCalled();
});

it('dismissing a sheet invalidates its in-flight sound owner', () => {
  render(
    <BottomSheet open title="Game" onClose={() => undefined}>
      Round
    </BottomSheet>,
  );
  const completed = beginInteraction();
  fireEvent.click(screen.getAllByRole('button', { name: 'Close' })[0]);
  expect(completed('game.reward')).toBe(false);
  expect(cues()).toEqual([]);
});

it.each(['dog', 'fox_snow', 'frog_blue', 'owl_midnight', 'squirrel_grey', 'doe_golden'])(
  'pet opening uses the %s family clip once and closing stays quiet',
  (species) => {
    usePets.setState({ pets: [makePet({ species_key: species })] });
    openPet('pet-1');
    openPet('pet-1');
    openPet(null);
    expect(sound.playInteractionSound).toHaveBeenCalledExactlyOnceWith('pet.open', {
      clip: `pet-${species.split('_')[0]}`,
    });
  },
);
