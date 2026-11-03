import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useGames, type GameScore, type GameSession } from '../src/data/games';
import { WordGuess } from '../src/features/games/WordGuess';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

let home: ReturnType<typeof componentHome>;
const onExit = vi.fn();
const onNewRound = vi.fn();

const round = (over: Partial<GameSession> = {}): GameSession => ({
  id: 'w1',
  room_id: home.room.id,
  game_key: 'word_guess',
  seed: 7,
  status: 'active',
  state: {},
  turn_user: home.profile.id, // set by start_game for every turn game; the word game must ignore it
  winner: null,
  started_by: home.profile.id,
  created_at: '2026-10-31T10:00:00Z',
  expires_at: '2026-11-02T10:00:00Z',
  finished_at: null,
  ...over,
});
const progress = (over: Record<string, unknown> = {}) => ({
  guesses: [],
  over: false,
  solved: false,
  score: null,
  answer: null,
  ...over,
});
const guessResult = (over: Record<string, unknown> = {}) => ({
  n: 1,
  pattern: 'xyxgx',
  solved: false,
  over: false,
  score: null,
  answer: null,
  awarded: 0,
  round_finished: false,
  winner: null,
  ...over,
});

/** Answers word_state with `state`, and word_guess with each result in turn. */
function server(state: object, ...results: object[]) {
  const guesses: string[] = [];
  const calls = mockHttp((call) => {
    if (call.url.pathname.endsWith('/word_state')) return jsonResponse(state);
    if (call.url.pathname.endsWith('/word_guess')) {
      guesses.push((call.body as { p_guess: string }).p_guess);
      return jsonResponse(results.shift() ?? guessResult());
    }
    if (call.url.pathname.endsWith('/game_rewards')) return jsonResponse([{ coins: 5 }]); // what the server says is earned today
    return jsonResponse([]);
  });
  return { calls, guesses };
}
async function open(session = round()) {
  useGames.setState({ sessions: [session] });
  const view = render(
    <WordGuess
      session={session}
      me={home.profile.id}
      partnerName="Ben"
      onExit={onExit}
      onNewRound={onNewRound}
    />,
  );
  await screen.findByRole('grid', { name: 'Your guesses' });
  return view;
}
const type = async (user: ReturnType<typeof userEvent.setup>, word: string) => {
  for (const letter of word)
    await user.click(screen.getByRole('button', { name: new RegExp(`^${letter}(,|$)`) }));
};
const message = () => screen.getByTestId('word-message').textContent;
const tile = (row: number, col: number) =>
  within(screen.getAllByRole('row')[row]).getAllByRole('gridcell')[col];

beforeEach(() => {
  home = componentHome();
  onExit.mockClear();
  onNewRound.mockClear();
  useGames.setState({ sessions: [], scores: [], games: [], earnedToday: 0, loaded: true });
});

describe('the board and keyboard', () => {
  it('shows six rows of five empty tiles and a keyboard with big keys', async () => {
    server(progress());
    await open();
    expect(screen.getAllByRole('row')).toHaveLength(6);
    expect(screen.getAllByRole('gridcell')).toHaveLength(30);
    expect(screen.getByRole('button', { name: 'q' }).className).toContain('min-h-11');
    expect(screen.getByRole('button', { name: 'Enter' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument();
  });

  it('types with the on-screen keys, deletes, and stops at five letters', async () => {
    const user = userEvent.setup();
    server(progress());
    await open();
    await type(user, 'crane');
    expect([0, 1, 2, 3, 4].map((c) => tile(0, c).textContent).join('')).toBe('crane');
    await user.click(screen.getByRole('button', { name: 'z' }));
    expect(tile(0, 4).textContent).toBe('e'); // a sixth letter is ignored
    await user.click(screen.getByRole('button', { name: 'Delete' }));
    expect(tile(0, 4).textContent).toBe('');
    expect(tile(0, 3).textContent).toBe('n');
  });

  it('also works with a physical keyboard, and ignores shortcuts and other keys', async () => {
    server(progress());
    await open();
    fireEvent.keyDown(window, { key: 'c' });
    fireEvent.keyDown(window, { key: 'R' });
    fireEvent.keyDown(window, { key: 'c', ctrlKey: true });
    fireEvent.keyDown(window, { key: '5' });
    fireEvent.keyDown(window, { key: 'Shift' });
    expect(tile(0, 0).textContent).toBe('c');
    expect(tile(0, 1).textContent).toBe('r');
    expect(tile(0, 2).textContent).toBe('');
    fireEvent.keyDown(window, { key: 'Backspace' });
    expect(tile(0, 1).textContent).toBe('');
  });
});

describe('guessing', () => {
  it('will not send a word that is too short or not in the word list', async () => {
    const user = userEvent.setup();
    const { calls } = server(progress());
    await open();
    await type(user, 'cra');
    await user.click(screen.getByRole('button', { name: 'Enter' }));
    expect(message()).toBe('Not enough letters.');
    await user.click(screen.getByRole('button', { name: 'Delete' }));
    await user.click(screen.getByRole('button', { name: 'Delete' }));
    await user.click(screen.getByRole('button', { name: 'Delete' }));
    await type(user, 'qwert');
    await user.click(screen.getByRole('button', { name: 'Enter' }));
    expect(message()).toBe("That's not in the word list.");
    expect(calls.filter((c) => c.url.pathname.endsWith('/word_guess'))).toHaveLength(0);
  });

  it('sends a real word, shows the server’s scoring with a label for each tile, and colours the keys', async () => {
    const user = userEvent.setup();
    const { guesses } = server(progress(), guessResult({ pattern: 'xygxg' }));
    await open();
    await type(user, 'crane');
    await user.click(screen.getByRole('button', { name: 'Enter' }));
    await screen.findByRole('gridcell', { name: 'C, not in the word' });
    expect(guesses).toEqual(['crane']);
    expect(tile(0, 1)).toHaveAccessibleName('R, in the word, elsewhere');
    expect(tile(0, 2)).toHaveAccessibleName('A, correct');
    expect(screen.getByRole('button', { name: 'a, correct' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'r, in the word, elsewhere' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'c, not in the word' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'q' })).toBeInTheDocument(); // untried letters stay plain
    expect(tile(1, 0).textContent).toBe(''); // the next guess starts on a fresh row
  });

  it('shows the three results with different borders as well as colours', async () => {
    const user = userEvent.setup();
    server(progress(), guessResult({ pattern: 'gyxgy' }));
    await open();
    await type(user, 'crane');
    await user.click(screen.getByRole('button', { name: 'Enter' }));
    await screen.findByRole('gridcell', { name: 'C, correct' });
    expect(tile(0, 0).className).toContain('border-4'); // correct
    expect(tile(0, 1).className).toContain('border-dashed'); // elsewhere
    expect(tile(0, 2).className).not.toContain('border-dashed');
    expect(tile(0, 2).className).not.toContain('border-4'); // absent
  });

  it('restores what you had already guessed when you come back to a round', async () => {
    server(
      progress({
        guesses: [
          { guess: 'crane', pattern: 'xxxxg' },
          { guess: 'slate', pattern: 'xxgxg' },
        ],
      }),
    );
    await open();
    expect(tile(0, 0).textContent).toBe('c');
    expect(tile(1, 0).textContent).toBe('s');
    expect(tile(2, 0).textContent).toBe('');
    const user = userEvent.setup();
    await type(user, 'ab');
    expect(tile(2, 0).textContent).toBe('a'); // the next guess is the third row
  });

  it('says why a guess was refused and keeps what you typed', async () => {
    const user = userEvent.setup();
    mockHttp((c) =>
      c.url.pathname.endsWith('/word_state')
        ? jsonResponse(progress())
        : apiError('this round has expired', 400),
    );
    await open();
    await type(user, 'crane');
    await user.click(screen.getByRole('button', { name: 'Enter' }));
    expect(await screen.findByText('That game has expired. Start a new one.')).toBeInTheDocument();
    expect(tile(0, 4).textContent).toBe('e');
  });

  it('ignores more taps while a guess is on its way', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    const calls = mockHttp((c) =>
      c.url.pathname.endsWith('/word_state') ? jsonResponse(progress()) : pending.promise,
    );
    await open();
    await type(user, 'crane');
    await user.click(screen.getByRole('button', { name: 'Enter' }));
    expect(screen.getByRole('button', { name: 'Enter' })).toBeDisabled();
    fireEvent.keyDown(window, { key: 'Enter' });
    expect(calls.filter((c) => c.url.pathname.endsWith('/word_guess'))).toHaveLength(1);
    await act(async () => pending.resolve(jsonResponse(guessResult())));
  });
});

describe('finishing', () => {
  it('shows the answer and your score when you solve it, and waits for your partner', async () => {
    const user = userEvent.setup();
    server(
      progress(),
      guessResult({
        n: 1,
        pattern: 'ggggg',
        solved: true,
        over: true,
        score: 1,
        answer: 'crane',
        awarded: 5,
      }),
    );
    await open();
    await type(user, 'crane');
    await user.click(screen.getByRole('button', { name: 'Enter' }));
    const result = await screen.findByTestId('word-result');
    expect(result).toHaveTextContent('You got it in 1!');
    expect(result).toHaveTextContent('The word was crane.');
    expect(result).toHaveTextContent('Waiting for Ben to play.');
    expect(screen.queryByRole('button', { name: 'a' })).not.toBeInTheDocument(); // the keyboard is gone
    expect(useGames.getState().earnedToday).toBe(5);
  });

  it('shows the answer after six misses', async () => {
    const user = userEvent.setup();
    server(
      progress({
        guesses: Array.from({ length: 5 }, () => ({ guess: 'slate', pattern: 'xxxxx' })),
      }),
      guessResult({ n: 6, over: true, score: 7, answer: 'crane' }),
    );
    await open();
    await type(user, 'about');
    await user.click(screen.getByRole('button', { name: 'Enter' }));
    const result = await screen.findByTestId('word-result');
    expect(result).toHaveTextContent('Out of guesses.');
    expect(result).toHaveTextContent('The word was crane.');
  });

  it('shows the result straight away if you finished earlier, without a keyboard', async () => {
    server(
      progress({
        over: true,
        solved: true,
        score: 4,
        answer: 'house',
        guesses: [{ guess: 'house', pattern: 'ggggg' }],
      }),
    );
    await open();
    expect(screen.getByTestId('word-result')).toHaveTextContent('You got it in 4!');
    expect(screen.queryByRole('button', { name: 'Enter' })).not.toBeInTheDocument();
  });
});

describe('comparing with your partner', () => {
  const done = progress({ over: true, solved: true, score: 3, answer: 'house', guesses: [] });
  const theirs = (score: number): GameScore => ({
    id: 's',
    session_id: 'w1',
    room_id: 'r',
    user_id: home.partner.id,
    score,
    details: {},
    created_at: '2026-10-31T11:00:00Z',
  });

  it('shows how your partner did once they have played, and who won when the round is over', async () => {
    server(done);
    useGames.setState({ scores: [theirs(5)] });
    await open(round({ status: 'finished', winner: home.profile.id, turn_user: null }));
    const result = screen.getByTestId('word-result');
    expect(result).toHaveTextContent('Ben got it in 5 guesses. You win the round!');
  });

  it.each([
    ['their win', 'partner', 2, 'Ben got it in 2 guesses. Ben wins the round.'],
    ['a tie', null, 3, "Ben got it in 3 guesses. It's a tie."],
  ] as const)('reports the outcome of %s', async (_name, who, score, text) => {
    server(done);
    useGames.setState({ scores: [theirs(score)] });
    await open(round({ status: 'finished', winner: who === 'partner' ? home.partner.id : null }));
    expect(screen.getByTestId('word-result')).toHaveTextContent(text);
  });

  it('says when your partner ran out of guesses, and does not say who won while the round is open', async () => {
    server(done);
    useGames.setState({ scores: [theirs(7)] });
    await open(round({ status: 'active' }));
    expect(screen.getByTestId('word-result')).toHaveTextContent('Ben ran out of guesses.');
    expect(screen.queryByText(/wins the round|You win/)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'New word' })).not.toBeInTheDocument();
  });

  it('offers a new word only once the round is over, and switches to it', async () => {
    const user = userEvent.setup();
    server(done);
    useGames.setState({ scores: [theirs(5)] });
    mockHttp((c) =>
      c.url.pathname.endsWith('/start_game')
        ? jsonResponse(round({ id: 'w2' }))
        : jsonResponse(done),
    );
    await open(round({ status: 'finished', winner: home.profile.id }));
    await user.click(screen.getByRole('button', { name: 'New word' }));
    expect(onNewRound).toHaveBeenCalledWith(expect.objectContaining({ id: 'w2' }));
  });
});

describe('when the round cannot be loaded', () => {
  it('says so and offers to try again, which loads it', async () => {
    const user = userEvent.setup();
    useOnline.setState({ online: false });
    useGames.setState({ sessions: [round()] });
    render(
      <WordGuess
        session={round()}
        me={home.profile.id}
        partnerName="Ben"
        onExit={onExit}
        onNewRound={onNewRound}
      />,
    );
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't reach the server");
    useOnline.setState({ online: true });
    server(progress());
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('grid', { name: 'Your guesses' })).toBeInTheDocument();
  });

  it('always lets you go back to the list', async () => {
    const user = userEvent.setup();
    server(progress());
    await open();
    await user.click(screen.getByRole('button', { name: 'Back to games' }));
    expect(onExit).toHaveBeenCalledOnce();
  });
});
