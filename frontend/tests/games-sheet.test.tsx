import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useGames, type GameScore, type GameSession } from '../src/data/games';
import * as feedback from '../src/features/decorate/editStore';
import { GamesSheet } from '../src/features/games/GamesSheet';
import type { GameModule, ScorePlayProps, TurnPlayProps } from '../src/features/games/registry';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { apiError, jsonResponse, mockHttp } from './support/http';
import * as sound from '../src/lib/sound';

let home: ReturnType<typeof componentHome>;
const ROOM = () => home.room.id;

function FakeScoreGame({ seed, practice, onFinish }: ScorePlayProps) {
  return (
    <div>
      <p>
        Board {seed}
        {practice ? ' (practice)' : ''}
      </p>
      <button onClick={() => onFinish(12, { moves: 12 })}>Finish with 12</button>
    </div>
  );
}
function FakeTurnGame({ session, partnerName }: TurnPlayProps) {
  return (
    <p>
      Turn board for {session.id} against {partnerName}
    </p>
  );
}
const modules: GameModule[] = [
  {
    key: 'memory',
    name: 'Memory match',
    blurb: 'Find the pairs.',
    kind: 'score',
    Play: FakeScoreGame,
  },
  {
    key: 'tictactoe',
    name: 'Tic-tac-toe',
    blurb: 'Three in a row.',
    kind: 'turn',
    turnBased: true,
    Play: FakeTurnGame,
  },
  {
    key: 'wordish',
    name: 'Wordish',
    blurb: 'A server-scored game both play on their own.',
    kind: 'turn',
    turnBased: false,
    Play: FakeTurnGame,
  },
];

const session = (over: Partial<GameSession> = {}): GameSession => ({
  id: 's1',
  room_id: '',
  game_key: 'memory',
  seed: 4242,
  status: 'active',
  state: {},
  turn_user: null,
  winner: null,
  started_by: home.profile.id,
  created_at: new Date().toISOString(),
  expires_at: new Date(Date.now() + 3_600_000).toISOString(),
  finished_at: null,
  ...over,
});
const score = (user: string, value: number, sessionId = 's1'): GameScore => ({
  id: `${sessionId}-${user}`,
  session_id: sessionId,
  room_id: '',
  user_id: user,
  score: value,
  details: {},
  created_at: new Date().toISOString(),
});
const rows = [
  { key: 'memory', name: 'Memory match', kind: 'score', higher_is_better: false, enabled: true },
  { key: 'tictactoe', name: 'Tic-tac-toe', kind: 'turn', higher_is_better: true, enabled: true },
  { key: 'wordish', name: 'Wordish', kind: 'turn', higher_is_better: false, enabled: true },
] as const;

beforeEach(() => {
  home = componentHome();
  useGames.setState({ games: [...rows], sessions: [], scores: [], earnedToday: 0, loaded: true });
  localStorage.clear();
});

const open = () => render(<GamesSheet open onClose={() => undefined} modules={modules} />);
const entry = (name: string) => screen.getByRole('heading', { name }).closest('li') as HTMLElement;

describe('mini-games list', () => {
  it('lists each game with its status and how many coins today’s games have earned', () => {
    useGames.setState({ earnedToday: 15 });
    open();
    expect(screen.getByRole('dialog', { name: 'Mini-games' })).toBeInTheDocument();
    expect(screen.getByTestId('game-coins')).toHaveTextContent('Game coins today: 15 of 20');
    expect(within(entry('Memory match')).getByText('Find the pairs.')).toBeInTheDocument();
    expect(within(entry('Memory match')).getByText('Start a round')).toBeInTheDocument();
    expect(within(entry('Memory match')).getByRole('button', { name: 'Start' })).toBeEnabled();
  });

  it('tells you when your partner is waiting for you, and when you are waiting for them', () => {
    useGames.setState({ sessions: [session()], scores: [score(home.partner.id, 14)] });
    const view = open();
    expect(
      within(entry('Memory match')).getByText('Ben played. Beat their score'),
    ).toBeInTheDocument();
    expect(within(entry('Memory match')).getByRole('button', { name: 'Play' })).toBeEnabled();
    view.unmount();
    useGames.setState({ scores: [score(home.profile.id, 9)] });
    open();
    expect(within(entry('Memory match')).getByText('Waiting for Ben to play')).toBeInTheDocument();
    expect(within(entry('Memory match')).getByRole('button', { name: 'Waiting' })).toBeDisabled();
  });

  it('shows the head-to-head record and your best score', () => {
    useGames.setState({
      sessions: [
        session({ id: 'a', status: 'finished', winner: home.profile.id }),
        session({ id: 'b', status: 'finished', winner: home.partner.id }),
        session({ id: 'c', status: 'finished', winner: home.profile.id }),
        session({ id: 'd', status: 'finished', winner: null }),
      ],
      scores: [score(home.profile.id, 14, 'a'), score(home.profile.id, 9, 'c')],
    });
    open();
    expect(within(entry('Memory match')).getByText(/You 2 - 1 Ben, 1 tied\./)).toBeInTheDocument();
    expect(within(entry('Memory match')).getByText(/Your best: 9\./)).toBeInTheDocument();
  });

  it('disables a game whose database row is not there yet', () => {
    useGames.setState({ games: [] });
    open();
    expect(within(entry('Memory match')).getByText('Not available yet.')).toBeInTheDocument();
    expect(within(entry('Memory match')).getByRole('button', { name: 'Start' })).toBeDisabled();
  });
});

describe('playing a score game', () => {
  const saved = (over = {}) => ({
    awarded: 5,
    finished: false,
    winner: null,
    earned_today: 5,
    ...over,
  });
  const server = (result: object) =>
    mockHttp((call) => {
      if (call.url.pathname.endsWith('/start_game'))
        return jsonResponse(session({ room_id: ROOM() }));
      if (call.url.pathname.endsWith('/submit_score')) return jsonResponse(result);
      return jsonResponse([]);
    });

  it.each([
    [5, false, null, 'game.reward'],
    [0, false, null, 'game.complete'],
    [0, true, null, 'game.draw'],
    [0, true, 'me', 'game.win'],
    [0, true, 'them', 'game.loss'],
  ] as const)(
    'owns one result cue for award=%s finished=%s winner=%s',
    async (awarded, finished, winner, cue) => {
      server(
        saved({
          awarded,
          finished,
          winner: winner === 'me' ? home.profile.id : winner === 'them' ? home.partner.id : null,
        }),
      );
      open();
      const user = userEvent.setup();
      await user.click(within(entry('Memory match')).getByRole('button', { name: 'Start' }));
      await user.click(screen.getByRole('button', { name: 'Finish with 12' }));
      expect(sound.playInteractionSound).toHaveBeenCalledExactlyOnceWith(
        cue,
        expect.objectContaining({ scope: expect.any(Number), operationId: expect.any(String) }),
      );
      expect(sound.playSound).not.toHaveBeenCalled();
    },
  );

  it('plays the shared board, submits the score and shows the coins and the wait', async () => {
    const user = userEvent.setup();
    const calls = server(saved());
    open();
    await user.click(within(entry('Memory match')).getByRole('button', { name: 'Start' }));
    expect(screen.getByRole('dialog', { name: 'Memory match' })).toBeInTheDocument();
    expect(screen.getByText('Board 4242')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Finish with 12' }));
    expect(calls.find((c) => c.url.pathname.endsWith('/submit_score'))?.body).toEqual({
      p_session: 's1',
      p_score: 12,
      p_details: { moves: 12 },
    });
    expect(await screen.findByTestId('game-score')).toHaveTextContent('12');
    expect(screen.getByText('+5 coins for the house.')).toBeInTheDocument();
    expect(screen.getByText('Waiting for Ben to play.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Back to games' }));
    expect(screen.getByRole('dialog', { name: 'Mini-games' })).toBeInTheDocument();
  });

  it.each([
    [{ finished: true, winner: null }, "It's a tie!"],
    [{ finished: true, winner: 'me' }, 'You won this round!'],
    [{ finished: true, winner: 'them' }, 'Ben won this round.'],
  ])('shows how a finished round ended: %j', async (result, text) => {
    const user = userEvent.setup();
    const winner =
      result.winner === 'me' ? home.profile.id : result.winner === 'them' ? home.partner.id : null;
    server(saved({ ...result, winner }));
    open();
    await user.click(within(entry('Memory match')).getByRole('button', { name: 'Start' }));
    await user.click(screen.getByRole('button', { name: 'Finish with 12' }));
    expect(await screen.findByText(text)).toBeInTheDocument();
  });

  it('says so when today’s game coins have run out', async () => {
    const user = userEvent.setup();
    server(saved({ awarded: 0, earned_today: 20 }));
    open();
    await user.click(within(entry('Memory match')).getByRole('button', { name: 'Start' }));
    await user.click(screen.getByRole('button', { name: 'Finish with 12' }));
    expect(await screen.findByText("You've reached today's 20 game coins.")).toBeInTheDocument();
  });

  it('plays offline as practice: nothing is sent and no coins are promised', async () => {
    const user = userEvent.setup();
    useOnline.setState({ online: false });
    const calls = mockHttp(() => jsonResponse([]));
    open();
    await user.click(within(entry('Memory match')).getByRole('button', { name: 'Start' }));
    expect(screen.getByText(/Board \d+ \(practice\)/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Finish with 12' }));
    expect(screen.getByText(/Practice round\. You're offline/)).toBeInTheDocument();
    expect(calls).toHaveLength(0);
    expect(sound.playInteractionSound).toHaveBeenCalledExactlyOnceWith('game.complete');
  });

  it('keeps a score finished just as the connection drops and says it will be sent', async () => {
    const user = userEvent.setup();
    server(saved());
    open();
    await user.click(within(entry('Memory match')).getByRole('button', { name: 'Start' }));
    useOnline.setState({ online: false });
    await user.click(screen.getByRole('button', { name: 'Finish with 12' }));
    expect(screen.getByText(/Saved on this device/)).toBeInTheDocument();
    expect(JSON.parse(localStorage.getItem('pocket-home.pending-scores') ?? '[]')).toHaveLength(1);
    expect(sound.playInteractionSound).toHaveBeenCalledExactlyOnceWith(
      'game.complete',
      expect.objectContaining({ scope: expect.any(Number) }),
    );
  });

  it('shows the server’s reason when a score is refused', async () => {
    const user = userEvent.setup();
    mockHttp((call) =>
      call.url.pathname.endsWith('/start_game')
        ? jsonResponse(session({ room_id: ROOM() }))
        : apiError('this round has expired', 400),
    );
    open();
    await user.click(within(entry('Memory match')).getByRole('button', { name: 'Start' }));
    await user.click(screen.getByRole('button', { name: 'Finish with 12' }));
    expect(feedback.toast).toHaveBeenCalledWith('That round has expired. Start a new one.');
  });

  it('does not open a game when the server refuses to start it', async () => {
    const user = userEvent.setup();
    mockHttp(() => apiError('unknown game', 400));
    open();
    await user.click(within(entry('Memory match')).getByRole('button', { name: 'Start' }));
    expect(feedback.toast).toHaveBeenCalledWith("That game isn't available.");
    expect(screen.getByRole('dialog', { name: 'Mini-games' })).toBeInTheDocument();
  });
});

describe('playing a turn game', () => {
  it('hands the round to the game module', async () => {
    const user = userEvent.setup();
    mockHttp(() =>
      jsonResponse(
        session({
          id: 'turn-1',
          game_key: 'tictactoe',
          room_id: ROOM(),
          turn_user: home.profile.id,
        }),
      ),
    );
    open();
    await user.click(within(entry('Tic-tac-toe')).getByRole('button', { name: 'Start' }));
    expect(screen.getByText('Turn board for turn-1 against Ben')).toBeInTheDocument();
  });

  it('needs a connection', async () => {
    const user = userEvent.setup();
    useOnline.setState({ online: false });
    open();
    await user.click(within(entry('Tic-tac-toe')).getByRole('button', { name: 'Start' }));
    expect(feedback.toast).toHaveBeenCalledWith('This game needs a connection.');
    expect(screen.queryByText(/Turn board/)).not.toBeInTheDocument();
  });
});

describe('closing', () => {
  it('leaves a game in progress when the sheet is closed', async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    mockHttp(() => jsonResponse(session({ room_id: ROOM() })));
    render(<GamesSheet open onClose={onClose} modules={modules} />);
    await user.click(within(entry('Memory match')).getByRole('button', { name: 'Start' }));
    await user.click(screen.getByText('Close'));
    expect(onClose).toHaveBeenCalledOnce();
  });
});

describe('turn-based and server-scored games in the list', () => {
  it('shows whose move it is in a turn-based game, and lets you open it either way', () => {
    useGames.setState({
      sessions: [session({ id: 't', game_key: 'tictactoe', turn_user: home.profile.id })],
    });
    const mine = open();
    expect(within(entry('Tic-tac-toe')).getByText('Your turn')).toBeInTheDocument();
    expect(within(entry('Tic-tac-toe')).getByRole('button', { name: 'Play' })).toBeEnabled();
    mine.unmount();
    useGames.setState({
      sessions: [session({ id: 't', game_key: 'tictactoe', turn_user: home.partner.id })],
    });
    open();
    expect(within(entry('Tic-tac-toe')).getByText('Waiting for Ben to move')).toBeInTheDocument();
    expect(within(entry('Tic-tac-toe')).getByRole('button', { name: 'View' })).toBeEnabled();
  });

  it('offers a fresh game once the last one is over', () => {
    useGames.setState({
      sessions: [
        session({ id: 't', game_key: 'tictactoe', status: 'finished', winner: home.profile.id }),
      ],
    });
    open();
    expect(within(entry('Tic-tac-toe')).getByText('Start a round')).toBeInTheDocument();
    expect(within(entry('Tic-tac-toe')).getByRole('button', { name: 'Start' })).toBeEnabled();
  });

  it('uses play-on-your-own-time status for a server-scored game that has no turns', () => {
    // The round has a turn_user (the starter) but this game does not alternate: only the scores matter.
    useGames.setState({
      sessions: [session({ id: 'w', game_key: 'wordish', turn_user: home.profile.id })],
      scores: [score(home.partner.id, 3, 'w')],
    });
    open();
    expect(within(entry('Wordish')).getByText('Ben played. Beat their score')).toBeInTheDocument();
    expect(within(entry('Wordish')).queryByText('Your turn')).not.toBeInTheDocument();
  });

  it('lets a game switch to a fresh round from inside it without going back to the list', async () => {
    const user = userEvent.setup();
    function Rematch({ session: round, onNewRound }: TurnPlayProps) {
      return (
        <div>
          <p>Round {round.id}</p>
          <button onClick={() => onNewRound(session({ id: 'second', game_key: 'tictactoe' }))}>
            Rematch
          </button>
        </div>
      );
    }
    mockHttp(() =>
      jsonResponse(
        session({
          id: 'first',
          game_key: 'tictactoe',
          room_id: home.room.id,
          turn_user: home.profile.id,
        }),
      ),
    );
    render(
      <GamesSheet
        open
        onClose={() => undefined}
        modules={[
          {
            key: 'tictactoe',
            name: 'Tic-tac-toe',
            blurb: 'x',
            kind: 'turn',
            turnBased: true,
            Play: Rematch,
          },
        ]}
      />,
    );
    await user.click(within(entry('Tic-tac-toe')).getByRole('button', { name: 'Start' }));
    expect(screen.getByText('Round first')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Rematch' }));
    expect(screen.getByText('Round second')).toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Tic-tac-toe' })).toBeInTheDocument();
  });
});
