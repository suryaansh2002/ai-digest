import { create } from 'zustand';
import { useOnline } from '../lib/online';
import { supabase } from './supabase';
import { refreshRoom, useSession } from './session';

export type GameRow = { key: string; name: string; kind: 'score' | 'turn'; higher_is_better: boolean; enabled: boolean };
export type GameSession = {
  id: string;
  room_id: string;
  game_key: string;
  seed: number;
  status: 'active' | 'finished' | 'expired';
  state: Record<string, unknown>;
  turn_user: string | null;
  winner: string | null;
  started_by: string;
  created_at: string;
  expires_at: string;
  finished_at: string | null;
};
export type GameScore = { id: string; session_id: string; room_id: string; user_id: string; score: number; details: Record<string, unknown>; created_at: string };

// Mirror award_game_coins in migration 0013. The database is what enforces them.
export const GAME_COINS_PER_ROUND = 5;
export const GAME_COINS_DAILY_CAP = 20;

type GamesState = { games: GameRow[]; sessions: GameSession[]; scores: GameScore[]; earnedToday: number; loaded: boolean };
export const useGames = create<GamesState>(() => ({ games: [], sessions: [], scores: [], earnedToday: 0, loaded: false }));

function explain(message: string) {
  if (message.includes('already played')) return "You've already played this round.";
  if (message.includes('expired')) return 'That round has expired. Start a new one.';
  if (message.includes('round is over')) return 'That round has already finished.';
  if (message.includes('unknown game')) return "That game isn't available.";
  return 'Something went wrong. Please try again.';
}

/** supabase-js reports a failed request as an error without a database code; real refusals carry one. */
const isNetworkFailure = (error: { code?: string }) => !error.code;

const randomSeed = () => 1 + Math.floor(Math.random() * 2_147_483_646);
const localToday = (timeZone: string) => new Date().toLocaleDateString('en-CA', { timeZone });

export async function fetchGames(roomId: string) {
  const timeZone = useSession.getState().room?.timezone ?? 'UTC';
  const [g, s, sc, r] = await Promise.all([
    supabase.from('games').select('*').eq('enabled', true).order('name'),
    supabase.from('game_sessions').select('*').eq('room_id', roomId).order('created_at', { ascending: false }).limit(300),
    supabase.from('game_scores').select('*').eq('room_id', roomId),
    supabase.from('game_rewards').select('coins').eq('reward_date', localToday(timeZone)),
  ]);
  if (g.error || s.error || sc.error) return;
  useGames.setState({
    games: g.data as GameRow[],
    sessions: s.data as GameSession[],
    scores: sc.data as GameScore[],
    earnedToday: (r.data as { coins: number }[] | null)?.[0]?.coins ?? 0,
    loaded: true,
  });
}

const upsert = <T extends { id: string }>(rows: T[], row: T) => (rows.some((r) => r.id === row.id) ? rows.map((r) => (r.id === row.id ? { ...r, ...row } : r)) : [row, ...rows]);

export function onSessionChange(kind: 'INSERT' | 'UPDATE' | 'DELETE', row: Partial<GameSession> & { id: string }) {
  useGames.setState((s) => ({ sessions: kind === 'DELETE' ? s.sessions.filter((x) => x.id !== row.id) : upsert(s.sessions, row as GameSession) }));
}
export function onScoreChange(kind: 'INSERT' | 'UPDATE' | 'DELETE', row: Partial<GameScore> & { id: string }) {
  useGames.setState((s) => ({ scores: kind === 'DELETE' ? s.scores.filter((x) => x.id !== row.id) : upsert(s.scores, row as GameScore) }));
}

// ---- reading the state (pure)

export type RoundState = 'new' | 'open' | 'beat' | 'waiting' | 'myTurn' | 'theirTurn';

/** What this round means for me: nobody has played, my partner is waiting for me, or I am waiting for them. */
export function roundState(session: GameSession | undefined, scores: GameScore[], me: string): RoundState {
  if (!session || session.status !== 'active') return 'new';
  const here = scores.filter((s) => s.session_id === session.id);
  if (here.some((s) => s.user_id === me)) return 'waiting';
  return here.length ? 'beat' : 'open';
}

/** For games that alternate moves: whose turn it is in the current round. */
export function turnState(session: GameSession | undefined, me: string): RoundState {
  if (!session || session.status !== 'active') return 'new';
  return session.turn_user === me ? 'myTurn' : 'theirTurn';
}

export const activeRound = (sessions: GameSession[], gameKey: string) =>
  sessions.find((s) => s.game_key === gameKey && s.status === 'active' && new Date(s.expires_at).getTime() > Date.now());

/** Finished rounds of one game: how many each of us has won. */
export function headToHead(sessions: GameSession[], gameKey: string, me: string) {
  const done = sessions.filter((s) => s.game_key === gameKey && s.status === 'finished');
  return {
    mine: done.filter((s) => s.winner === me).length,
    theirs: done.filter((s) => s.winner && s.winner !== me).length,
    ties: done.filter((s) => !s.winner).length,
  };
}

/** Best score a person has posted in a game (what "best" means depends on the game), or null. */
export function bestScore(sessions: GameSession[], scores: GameScore[], game: GameRow, userId: string): number | null {
  const ids = new Set(sessions.filter((s) => s.game_key === game.key).map((s) => s.id));
  const mine = scores.filter((s) => s.user_id === userId && ids.has(s.session_id)).map((s) => s.score);
  if (!mine.length) return null;
  return game.higher_is_better ? Math.max(...mine) : Math.min(...mine);
}

// ---- playing

export type Round = { session: GameSession } | { practice: true; seed: number } | { error: string };

/** Joins or starts the shared round. With no connection you get a practice round: same game, nothing recorded. */
export async function startRound(roomId: string, gameKey: string): Promise<Round> {
  if (!useOnline.getState().online) return { practice: true, seed: randomSeed() };
  const { data, error } = await supabase.rpc('start_game', { p_room: roomId, p_game: gameKey });
  if (error) return isNetworkFailure(error) ? { practice: true, seed: randomSeed() } : { error: explain(error.message) };
  const session = data as GameSession;
  onSessionChange('INSERT', session);
  return { session };
}

export type Submitted = { awarded: number; finished: boolean; winner: string | null; earned_today: number };
export type SubmitResult = { saved: Submitted } | { queued: true } | { error: string };

type Pending = { sessionId: string; score: number; details: Record<string, unknown> };
const PENDING_KEY = 'pocket-home.pending-scores';

function readPending(): Pending[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(PENDING_KEY) ?? '[]');
    return Array.isArray(parsed) ? (parsed as Pending[]) : [];
  } catch {
    return [];
  }
}
function writePending(items: Pending[]) {
  try {
    localStorage.setItem(PENDING_KEY, JSON.stringify(items));
  } catch {
    /* storage unavailable: the score is simply not kept */
  }
}
export const pendingScores = () => readPending();

async function send(item: Pending): Promise<{ saved: Submitted } | { error: string; network: boolean }> {
  const { data, error } = await supabase.rpc('submit_score', { p_session: item.sessionId, p_score: item.score, p_details: item.details });
  if (error) return { error: explain(error.message), network: isNetworkFailure(error) };
  return { saved: data as Submitted };
}

function applySaved(roomId: string, saved: Submitted) {
  useGames.setState({ earnedToday: saved.earned_today });
  void fetchGames(roomId);
  void refreshRoom(roomId); // the shared wallet changed
}

/** Submits my score. If the connection is gone the result is kept on this device and sent later. */
export async function submitRound(session: GameSession, score: number, details: Record<string, unknown> = {}): Promise<SubmitResult> {
  const item = { sessionId: session.id, score, details };
  const queue = (): SubmitResult => {
    writePending([...readPending().filter((p) => p.sessionId !== item.sessionId), item]);
    return { queued: true };
  };
  if (!useOnline.getState().online) return queue();
  const result = await send(item);
  if ('error' in result) return result.network ? queue() : { error: result.error };
  applySaved(session.room_id, result.saved);
  return { saved: result.saved };
}

let flushing = false;
/** Sends scores played offline. Call when the connection returns. A refusal (for example the round ended) drops the item. */
export async function flushPending(): Promise<number> {
  if (flushing || !useOnline.getState().online) return 0;
  flushing = true;
  let saved = 0;
  try {
    for (const item of readPending()) {
      const result = await send(item);
      if ('error' in result && result.network) break; // still no connection: keep the rest
      writePending(readPending().filter((p) => p.sessionId !== item.sessionId));
      if ('saved' in result) {
        saved++;
        const roomId = useSession.getState().room?.id;
        if (roomId) applySaved(roomId, result.saved);
      }
    }
  } finally {
    flushing = false;
  }
  return saved;
}

if (typeof window !== 'undefined') window.addEventListener('online', () => void flushPending());

// ---- turn-based and server-scored games

function explainGame(message: string) {
  if (message.includes('not your turn')) return "It's not your turn.";
  if (message.includes('cell taken')) return 'That square is already taken.';
  if (message.includes('invalid cell')) return "That isn't a square on the board.";
  if (message.includes('round is over')) return 'That game has already finished.';
  if (message.includes('expired')) return 'That game has expired. Start a new one.';
  if (message.includes('already finished')) return "You've already finished this word.";
  if (message.includes('invalid guess')) return 'A guess is five letters.';
  return 'Something went wrong. Please try again.';
}
const NEEDS_CONNECTION = "Couldn't reach the server. Check your connection and try again.";

/** Plays a tic-tac-toe move. The database checks everything; the returned round replaces ours. */
export async function tttMove(session: GameSession, cell: number): Promise<{ session: GameSession } | { error: string }> {
  if (!useOnline.getState().online) return { error: NEEDS_CONNECTION };
  const { data, error } = await supabase.rpc('ttt_move', { p_session: session.id, p_cell: cell });
  if (error) return { error: isNetworkFailure(error) ? NEEDS_CONNECTION : explainGame(error.message) };
  const next = data as GameSession;
  onSessionChange('UPDATE', next);
  if (next.status === 'finished') {
    void fetchGames(next.room_id);
    void refreshRoom(next.room_id); // the shared wallet changed
  }
  return { session: next };
}

export type WordProgress = {
  guesses: { guess: string; pattern: string }[];
  over: boolean;
  solved: boolean;
  score: number | null;
  /** Only present once your own game is over. */
  answer: string | null;
};
export type WordResult = {
  n: number;
  pattern: string;
  solved: boolean;
  over: boolean;
  score: number | null;
  answer: string | null;
  awarded: number;
  round_finished: boolean;
  winner: string | null;
};

export async function wordState(sessionId: string): Promise<WordProgress | { error: string }> {
  if (!useOnline.getState().online) return { error: NEEDS_CONNECTION };
  const { data, error } = await supabase.rpc('word_state', { p_session: sessionId });
  if (error) return { error: isNetworkFailure(error) ? NEEDS_CONNECTION : explainGame(error.message) };
  return data as WordProgress;
}

/** One guess, scored by the server. When it ends your game the coins and the round are refreshed. */
export async function wordGuess(session: GameSession, guess: string): Promise<WordResult | { error: string }> {
  if (!useOnline.getState().online) return { error: NEEDS_CONNECTION };
  const { data, error } = await supabase.rpc('word_guess', { p_session: session.id, p_guess: guess });
  if (error) return { error: isNetworkFailure(error) ? NEEDS_CONNECTION : explainGame(error.message) };
  const result = data as WordResult;
  if (result.over) {
    useGames.setState((s) => ({ earnedToday: s.earnedToday + result.awarded }));
    void fetchGames(session.room_id);
    void refreshRoom(session.room_id);
  }
  return result;
}
