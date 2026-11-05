import { useState } from 'react';
import {
  GAME_COINS_DAILY_CAP,
  GAME_COINS_PER_ROUND,
  activeRound,
  bestScore,
  headToHead,
  roundState,
  startRound,
  submitRound,
  turnState,
  useGames,
  type GameRow,
  type GameSession,
  type RoundState,
  type Submitted,
} from '../../data/games';
import { useSession } from '../../data/session';
import { beginInteraction } from '../../lib/interaction';
import { playInteractionSound, resetAudioScope } from '../../lib/sound';
import { BottomSheet } from '../../ui/BottomSheet';
import { toast } from '../decorate/editStore';
import { GAME_MODULES, type GameModule } from './registry';

const STATUS_TEXT: Record<RoundState, (partner: string) => string> = {
  new: () => 'Start a round',
  open: () => 'A round is open',
  beat: (partner) => `${partner} played. Beat their score`,
  waiting: (partner) => `Waiting for ${partner} to play`,
  myTurn: () => 'Your turn',
  theirTurn: (partner) => `Waiting for ${partner} to move`,
};

type Playing =
  | { module: GameModule; practice: false; session: GameSession }
  | { module: GameModule; practice: true; seed: number };
type Outcome = { score: number; saved?: Submitted; queued?: boolean; practice?: boolean };

/** The Mini-games screen: the list of games, then the game itself, then the result. */
export function GamesSheet({
  open,
  onClose,
  modules = GAME_MODULES,
}: {
  open: boolean;
  onClose: () => void;
  modules?: GameModule[];
}) {
  const { profile, room, members } = useSession();
  const { games, sessions, scores, earnedToday } = useGames();
  const [playing, setPlaying] = useState<Playing | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [busy, setBusy] = useState(false);
  const partner = members.find((m) => m.id !== profile?.id);
  const partnerName = partner?.display_name ?? 'your partner';
  if (!profile || !room) return null;
  const me = profile.id;

  async function play(module: GameModule) {
    if (busy || !room) return;
    setBusy(true);
    const round = await startRound(room.id, module.key);
    setBusy(false);
    if ('error' in round) return toast(round.error);
    if ('practice' in round && module.kind === 'turn')
      return toast('This game needs a connection.');
    setOutcome(null);
    setPlaying(
      'session' in round
        ? { module, practice: false, session: round.session }
        : { module, practice: true, seed: round.seed },
    );
  }

  async function finish(score: number, details?: Record<string, unknown>) {
    if (!playing) return;
    if (playing.practice) {
      playInteractionSound('game.complete');
      setOutcome({ score, practice: true });
      return;
    }
    const sound = beginInteraction();
    const result = await submitRound(playing.session, score, details);
    if ('error' in result) {
      sound('action.reject');
      toast(result.error);
      setOutcome({ score });
    } else if ('queued' in result) {
      sound('game.complete');
      setOutcome({ score, queued: true });
    } else {
      sound(
        result.saved.awarded > 0
          ? 'game.reward'
          : !result.saved.finished
            ? 'game.complete'
            : !result.saved.winner
              ? 'game.draw'
              : result.saved.winner === me
                ? 'game.win'
                : 'game.loss',
      );
      setOutcome({ score, saved: result.saved });
    }
  }

  function leave() {
    resetAudioScope();
    setPlaying(null);
    setOutcome(null);
  }
  function close() {
    leave();
    onClose();
  }

  const title = playing ? playing.module.name : 'Mini-games';
  return (
    <BottomSheet open={open} title={title} onClose={close}>
      {playing && !outcome ? (
        playing.module.kind === 'score' ? (
          <playing.module.Play
            seed={playing.practice ? playing.seed : playing.session.seed}
            practice={playing.practice}
            onFinish={(score, details) => void finish(score, details)}
            onExit={leave}
          />
        ) : playing.practice ? null : (
          <playing.module.Play
            session={playing.session}
            me={me}
            partnerName={partnerName}
            onExit={leave}
            onNewRound={(session) =>
              setPlaying({ module: playing.module, practice: false, session })
            }
          />
        )
      ) : outcome && playing ? (
        <Result outcome={outcome} partnerName={partnerName} me={me} onBack={leave} />
      ) : (
        <>
          <p className="mb-3 text-sm" data-testid="game-coins">
            Game coins today: <strong className="font-pixel">{earnedToday}</strong> of{' '}
            {GAME_COINS_DAILY_CAP}
            <span className="block text-xs opacity-70">
              {GAME_COINS_PER_ROUND} coins for each round you play, for the shared wallet.
            </span>
          </p>
          <ul className="grid gap-2">
            {modules.map((module) => {
              const game = games.find((g) => g.key === module.key);
              return (
                <li key={module.key} className="pixel-panel p-3">
                  <GameRowView
                    module={module}
                    game={game}
                    state={
                      module.kind === 'turn' && module.turnBased
                        ? turnState(activeRound(sessions, module.key), me)
                        : roundState(activeRound(sessions, module.key), scores, me)
                    }
                    partnerName={partnerName}
                    summary={game ? summarise(game, sessions, scores, me, partner?.id) : null}
                    partnerLabel={partnerName}
                    disabled={busy}
                    onPlay={() => void play(module)}
                  />
                </li>
              );
            })}
          </ul>
        </>
      )}
    </BottomSheet>
  );
}

function summarise(
  game: GameRow,
  sessions: GameSession[],
  scores: Parameters<typeof bestScore>[1],
  me: string,
  partnerId?: string,
) {
  const record = headToHead(sessions, game.key, me);
  return {
    record,
    mine: bestScore(sessions, scores, game, me),
    theirs: partnerId ? bestScore(sessions, scores, game, partnerId) : null,
  };
}

function GameRowView({
  module,
  game,
  state,
  partnerName,
  summary,
  partnerLabel,
  disabled,
  onPlay,
}: {
  module: GameModule;
  game: GameRow | undefined;
  state: RoundState;
  partnerName: string;
  summary: ReturnType<typeof summarise> | null;
  partnerLabel: string;
  disabled: boolean;
  onPlay: () => void;
}) {
  const waiting = state === 'waiting';
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <h3 className="font-pixel text-lg">{module.name}</h3>
        <p className="text-xs opacity-80">{module.blurb}</p>
        <p className="mt-1 text-xs">{STATUS_TEXT[state](partnerName)}</p>
        {summary && (
          <p className="text-xs opacity-80">
            {summary.record.mine + summary.record.theirs + summary.record.ties > 0 &&
              `You ${summary.record.mine} - ${summary.record.theirs} ${partnerLabel}${summary.record.ties ? `, ${summary.record.ties} tied` : ''}. `}
            {summary.mine !== null && `Your best: ${summary.mine}.`}
          </p>
        )}
        {!game && <p className="text-xs opacity-70">Not available yet.</p>}
      </div>
      <button
        className="pixel-btn shrink-0"
        disabled={disabled || !game || waiting}
        onClick={onPlay}
      >
        {state === 'beat' || state === 'myTurn' || state === 'open'
          ? 'Play'
          : state === 'theirTurn'
            ? 'View'
            : waiting
              ? 'Waiting'
              : 'Start'}
      </button>
    </div>
  );
}

function Result({
  outcome,
  partnerName,
  me,
  onBack,
}: {
  outcome: Outcome;
  partnerName: string;
  me: string;
  onBack: () => void;
}) {
  const finished = outcome.saved?.finished ?? false;
  const winner = outcome.saved?.winner ?? null;
  return (
    <div className="grid gap-3 text-center">
      <p className="font-pixel text-3xl" data-testid="game-score">
        {outcome.score}
      </p>
      {outcome.practice ? (
        <p className="text-sm">
          Practice round. You&apos;re offline, so this isn&apos;t recorded and earns no coins.
        </p>
      ) : outcome.queued ? (
        <p className="text-sm">
          Saved on this device. It will be sent, and the coins added, when you&apos;re back online.
        </p>
      ) : outcome.saved ? (
        <>
          <p className="text-sm">
            {outcome.saved.awarded > 0
              ? `+${outcome.saved.awarded} coins for the house.`
              : `You've reached today's ${GAME_COINS_DAILY_CAP} game coins.`}
          </p>
          <p className="text-sm">
            {finished
              ? winner === null
                ? "It's a tie!"
                : winner === me
                  ? 'You won this round!'
                  : `${partnerName} won this round.`
              : `Waiting for ${partnerName} to play.`}
          </p>
        </>
      ) : null}
      <button className="pixel-btn" onClick={onBack}>
        Back to games
      </button>
    </div>
  );
}
