import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  activeRound,
  bestScore,
  flushPending,
  headToHead,
  pendingScores,
  roundState,
  startRound,
  submitRound,
  tttMove,
  turnState,
  useGames,
  wordGuess,
  wordState,
  type GameRow,
  type GameScore,
  type GameSession,
} from '../src/data/games';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { apiError, jsonResponse, mockHttp } from './support/http';

const ME = '00000000-0000-4000-8000-000000000001';
const THEM = '00000000-0000-4000-8000-000000000003';
const ROOM = '00000000-0000-4000-8000-0000000000aa';
const future = () => new Date(Date.now() + 3_600_000).toISOString();

const session = (over: Partial<GameSession> = {}): GameSession => ({
  id: 's1',
  room_id: ROOM,
  game_key: 'memory',
  seed: 42,
  status: 'active',
  state: {},
  turn_user: null,
  winner: null,
  started_by: ME,
  created_at: new Date().toISOString(),
  expires_at: future(),
  finished_at: null,
  ...over,
});
const score = (user: string, value: number, sessionId = 's1'): GameScore => ({
  id: `${sessionId}-${user}`,
  session_id: sessionId,
  room_id: ROOM,
  user_id: user,
  score: value,
  details: {},
  created_at: new Date().toISOString(),
});
const game = (over: Partial<GameRow> = {}): GameRow => ({
  key: 'memory',
  name: 'Memory',
  kind: 'score',
  higher_is_better: false,
  enabled: true,
  ...over,
});

beforeEach(() => {
  componentHome();
  localStorage.clear();
  useGames.setState({ games: [], sessions: [], scores: [], earnedToday: 0, loaded: false });
});

describe('reading a round', () => {
  it('knows whose move it is from the scores', () => {
    const s = session();
    expect(roundState(undefined, [], ME)).toBe('new');
    expect(roundState(session({ status: 'finished' }), [], ME)).toBe('new');
    expect(roundState(s, [], ME)).toBe('open');
    expect(roundState(s, [score(THEM, 9)], ME)).toBe('beat');
    expect(roundState(s, [score(ME, 9)], ME)).toBe('waiting');
    expect(roundState(s, [score(ME, 9), score(THEM, 3)], ME)).toBe('waiting');
  });

  it('only counts an unexpired active round as the current one', () => {
    const sessions = [
      session({ id: 'old', expires_at: new Date(Date.now() - 1000).toISOString() }),
      session({ id: 'done', status: 'finished' }),
    ];
    expect(activeRound(sessions, 'memory')).toBeUndefined();
    expect(activeRound([...sessions, session({ id: 'now' })], 'memory')?.id).toBe('now');
    expect(activeRound([session({ game_key: 'other' })], 'memory')).toBeUndefined();
  });

  it('keeps a head-to-head record from finished rounds only', () => {
    const sessions = [
      session({ id: 'a', status: 'finished', winner: ME }),
      session({ id: 'b', status: 'finished', winner: ME }),
      session({ id: 'c', status: 'finished', winner: THEM }),
      session({ id: 'd', status: 'finished', winner: null }),
      session({ id: 'e', status: 'active' }),
      session({ id: 'f', status: 'expired' }),
      session({ id: 'g', status: 'finished', winner: ME, game_key: 'other' }),
    ];
    expect(headToHead(sessions, 'memory', ME)).toEqual({ mine: 2, theirs: 1, ties: 1 });
    expect(headToHead(sessions, 'memory', THEM)).toEqual({ mine: 1, theirs: 2, ties: 1 });
  });

  it('reports a best score using each game’s own idea of better', () => {
    const sessions = [
      session({ id: 'a' }),
      session({ id: 'b' }),
      session({ id: 'c', game_key: 'other' }),
    ];
    const scores = [score(ME, 14, 'a'), score(ME, 9, 'b'), score(ME, 1, 'c'), score(THEM, 5, 'a')];
    expect(bestScore(sessions, scores, game({ higher_is_better: false }), ME)).toBe(9);
    expect(bestScore(sessions, scores, game({ higher_is_better: true }), ME)).toBe(14);
    expect(bestScore(sessions, scores, game(), '00000000-0000-4000-8000-000000000099')).toBeNull();
  });
});

describe('starting a round', () => {
  it('joins the shared round from the server', async () => {
    const calls = mockHttp(() => jsonResponse(session()));
    const round = await startRound(ROOM, 'memory');
    expect(round).toEqual({
      session: session({ created_at: expect.any(String), expires_at: expect.any(String) }),
    });
    expect(calls[0].url.pathname).toBe('/rest/v1/rpc/start_game');
    expect(calls[0].body).toEqual({ p_room: ROOM, p_game: 'memory' });
    expect(useGames.getState().sessions.map((s) => s.id)).toEqual(['s1']);
  });

  it('gives a practice round with no connection, without asking the server', async () => {
    useOnline.setState({ online: false });
    const calls = mockHttp(() => jsonResponse(session()));
    const round = await startRound(ROOM, 'memory');
    expect(round).toMatchObject({ practice: true, seed: expect.any(Number) });
    expect(calls).toHaveLength(0);
  });

  it('falls back to practice when the request cannot reach the server', async () => {
    vi.mocked(fetch).mockRejectedValue(new TypeError('Failed to fetch'));
    expect(await startRound(ROOM, 'memory')).toMatchObject({ practice: true });
  });

  it('explains a refusal instead of hiding it behind practice', async () => {
    mockHttp(() => apiError('unknown game', 400));
    expect(await startRound(ROOM, 'memory')).toEqual({ error: "That game isn't available." });
  });
});

describe('submitting a score', () => {
  const saved = { awarded: 5, finished: false, winner: null, earned_today: 5 };

  it('sends the score and updates what is earned today', async () => {
    const calls = mockHttp((call) =>
      call.url.pathname.endsWith('/submit_score') ? jsonResponse(saved) : jsonResponse([]),
    );
    const result = await submitRound(session(), 12, { moves: 12 });
    expect(result).toEqual({ saved });
    expect(calls[0].body).toEqual({ p_session: 's1', p_score: 12, p_details: { moves: 12 } });
    expect(useGames.getState().earnedToday).toBe(5);
    expect(pendingScores()).toEqual([]);
  });

  it('keeps an offline score on the device and sends nothing', async () => {
    useOnline.setState({ online: false });
    const calls = mockHttp(() => jsonResponse(saved));
    expect(await submitRound(session(), 12)).toEqual({ queued: true });
    expect(calls).toHaveLength(0);
    expect(pendingScores()).toEqual([{ sessionId: 's1', score: 12, details: {} }]);
  });

  it('keeps the score when the request fails in transit', async () => {
    vi.mocked(fetch).mockRejectedValue(new TypeError('Failed to fetch'));
    expect(await submitRound(session(), 12)).toEqual({ queued: true });
    expect(pendingScores()).toHaveLength(1);
  });

  it('does not keep a score the server refused', async () => {
    mockHttp(() => apiError('already played this round', 400));
    expect(await submitRound(session(), 12)).toEqual({
      error: "You've already played this round.",
    });
    expect(pendingScores()).toEqual([]);
  });

  it('keeps only the latest offline score for a round', async () => {
    useOnline.setState({ online: false });
    await submitRound(session(), 12);
    await submitRound(session(), 8);
    expect(pendingScores()).toEqual([{ sessionId: 's1', score: 8, details: {} }]);
  });
});

describe('sending scores played offline', () => {
  const queue = async (...ids: string[]) => {
    useOnline.setState({ online: false });
    for (const id of ids) await submitRound(session({ id }), 7);
    useOnline.setState({ online: true });
  };

  it('sends everything once the connection returns and empties the queue', async () => {
    await queue('a', 'b');
    const calls = mockHttp((call) =>
      call.url.pathname.endsWith('/submit_score')
        ? jsonResponse({ awarded: 5, finished: false, winner: null, earned_today: 10 })
        : jsonResponse([]),
    );
    expect(await flushPending()).toBe(2);
    expect(
      calls
        .filter((c) => c.url.pathname.endsWith('/submit_score'))
        .map((c) => (c.body as { p_session: string }).p_session),
    ).toEqual(['a', 'b']);
    expect(pendingScores()).toEqual([]);
  });

  it('stops and keeps the rest while the connection is still down', async () => {
    await queue('a', 'b');
    vi.mocked(fetch).mockRejectedValue(new TypeError('Failed to fetch'));
    expect(await flushPending()).toBe(0);
    expect(pendingScores().map((p) => p.sessionId)).toEqual(['a', 'b']);
  });

  it('drops a score whose round ended meanwhile and carries on', async () => {
    await queue('a', 'b');
    mockHttp((call) =>
      (call.body as { p_session?: string }).p_session === 'a'
        ? apiError('this round has expired', 400)
        : jsonResponse({ awarded: 5, finished: false, winner: null, earned_today: 5 }),
    );
    expect(await flushPending()).toBe(1);
    expect(pendingScores()).toEqual([]);
  });

  it('does nothing while offline, and never runs two flushes at once', async () => {
    await queue('a');
    useOnline.setState({ online: false });
    expect(await flushPending()).toBe(0);
    useOnline.setState({ online: true });
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const calls = mockHttp(async () => {
      await gate;
      return jsonResponse({ awarded: 5, finished: false, winner: null, earned_today: 5 });
    });
    const first = flushPending();
    expect(await flushPending()).toBe(0);
    release();
    expect(await first).toBe(1);
    expect(calls.filter((c) => c.url.pathname.endsWith('/submit_score'))).toHaveLength(1);
  });

  it('survives unreadable stored data', () => {
    localStorage.setItem('pocket-home.pending-scores', '{not json');
    expect(pendingScores()).toEqual([]);
    localStorage.setItem('pocket-home.pending-scores', '{"a":1}');
    expect(pendingScores()).toEqual([]);
  });
});

describe('turn-based games', () => {
  it('says whose move it is', () => {
    expect(turnState(undefined, ME)).toBe('new');
    expect(turnState(session({ turn_user: ME }), ME)).toBe('myTurn');
    expect(turnState(session({ turn_user: THEM }), ME)).toBe('theirTurn');
    expect(turnState(session({ status: 'finished', turn_user: null }), ME)).toBe('new');
    expect(turnState(session({ status: 'expired' }), ME)).toBe('new');
  });

  it('plays a move and replaces our copy of the round with the one the server returns', async () => {
    useGames.setState({ sessions: [session({ turn_user: ME })] });
    const next = session({
      turn_user: THEM,
      state: { cells: ['X', '', '', '', '', '', '', '', ''], last: 0 },
    });
    const calls = mockHttp(() => jsonResponse(next));
    expect(await tttMove(session(), 0)).toEqual({ session: next });
    expect(calls[0].url.pathname).toBe('/rest/v1/rpc/ttt_move');
    expect(calls[0].body).toEqual({ p_session: 's1', p_cell: 0 });
    expect(useGames.getState().sessions[0]).toMatchObject({ turn_user: THEM, state: { last: 0 } });
  });

  it('refreshes the wallet and the list when a move ends the game', async () => {
    const done = session({ status: 'finished', winner: ME, turn_user: null });
    const calls = mockHttp((call) =>
      call.url.pathname.endsWith('/ttt_move') ? jsonResponse(done) : jsonResponse([]),
    );
    await tttMove(session(), 4);
    await vi.waitFor(() => expect(calls.some((c) => c.url.pathname.endsWith('/rooms'))).toBe(true));
    expect(calls.some((c) => c.url.pathname.endsWith('/game_sessions'))).toBe(true);
  });

  it.each([
    ['not your turn', "It's not your turn."],
    ['cell taken', 'That square is already taken.'],
    ['invalid cell', "That isn't a square on the board."],
    ['this round is over', 'That game has already finished.'],
    ['this round has expired', 'That game has expired. Start a new one.'],
    ['something odd', 'Something went wrong. Please try again.'],
  ])('explains a refusal: %s', async (message, text) => {
    mockHttp(() => apiError(message, 400));
    expect(await tttMove(session(), 1)).toEqual({ error: text });
  });

  it('does not ask the server while offline, and says so when the request cannot reach it', async () => {
    useOnline.setState({ online: false });
    const calls = mockHttp(() => jsonResponse(session()));
    expect(await tttMove(session(), 1)).toEqual({
      error: "Couldn't reach the server. Check your connection and try again.",
    });
    expect(calls).toHaveLength(0);
    useOnline.setState({ online: true });
    vi.mocked(fetch).mockRejectedValue(new TypeError('Failed to fetch'));
    expect(await tttMove(session(), 1)).toMatchObject({
      error: expect.stringContaining("Couldn't reach"),
    });
  });
});

describe('word guess calls', () => {
  const result = {
    n: 3,
    pattern: 'ggggg',
    solved: true,
    over: true,
    score: 3,
    answer: 'crane',
    awarded: 5,
    round_finished: false,
    winner: null,
  };

  it('loads your own progress', async () => {
    const progress = {
      guesses: [{ guess: 'slate', pattern: 'xxgxg' }],
      over: false,
      solved: false,
      score: null,
      answer: null,
    };
    const calls = mockHttp(() => jsonResponse(progress));
    expect(await wordState('s1')).toEqual(progress);
    expect(calls[0].url.pathname).toBe('/rest/v1/rpc/word_state');
    expect(calls[0].body).toEqual({ p_session: 's1' });
  });

  it('sends a guess, and adds a finished game to what you have earned today', async () => {
    useGames.setState({ earnedToday: 5 });
    const calls = mockHttp((call) =>
      call.url.pathname.endsWith('/word_guess') ? jsonResponse(result) : jsonResponse([]),
    );
    expect(await wordGuess(session({ game_key: 'word_guess' }), 'crane')).toEqual(result);
    expect(calls[0].body).toEqual({ p_session: 's1', p_guess: 'crane' });
    expect(useGames.getState().earnedToday).toBe(10);
    await vi.waitFor(() => expect(calls.some((c) => c.url.pathname.endsWith('/rooms'))).toBe(true));
  });

  it('does not touch the wallet for a guess that did not end the game', async () => {
    const calls = mockHttp(() =>
      jsonResponse({
        ...result,
        solved: false,
        over: false,
        score: null,
        answer: null,
        awarded: 0,
      }),
    );
    await wordGuess(session(), 'slate');
    expect(calls).toHaveLength(1);
    expect(useGames.getState().earnedToday).toBe(0);
  });

  it.each([
    ['invalid guess', 'A guess is five letters.'],
    ['already finished', "You've already finished this word."],
    ['this round is over', 'That game has already finished.'],
  ])('explains a refusal: %s', async (message, text) => {
    mockHttp(() => apiError(message, 400));
    expect(await wordGuess(session(), 'slate')).toEqual({ error: text });
    expect(await wordState('s1')).toEqual({ error: text });
  });

  it('needs a connection', async () => {
    useOnline.setState({ online: false });
    expect(await wordGuess(session(), 'slate')).toMatchObject({
      error: expect.stringContaining("Couldn't reach"),
    });
    expect(await wordState('s1')).toMatchObject({
      error: expect.stringContaining("Couldn't reach"),
    });
  });
});
