/** Shared choreography for the offline gallery and isolated Phaser proof only. */
export type PoseFrame = {
  x: number;
  y: number;
  w: number;
  h: number;
  origin: number[];
  bounds: number[];
};
export type PoseSequence = {
  frames: PoseFrame[];
  origin: number[];
  entry: PoseFrame[];
  exit: PoseFrame[];
  standing: PoseFrame[];
  walking: PoseFrame[];
  approaching: PoseFrame[];
};
export type PoseView = {
  action: string;
  sleepLength?: string | null;
  facing?: string | null;
  flipped: boolean;
};
export const CYCLE = [
  { phase: 'Standing', group: 'standing', index: 0, distance: 28, duration: 600 },
  { phase: 'Approach', group: 'approaching', index: 0, distance: 22, duration: 140 },
  { phase: 'Approach', group: 'approaching', index: 1, distance: 16, duration: 140 },
  { phase: 'Enter', group: 'entry', index: 0, distance: 12, duration: 80 },
  { phase: 'Enter', group: 'entry', index: 1, distance: 6, duration: 80 },
  { phase: 'Enter', group: 'entry', index: 2, distance: 0, duration: 80 },
  { phase: 'Hold', group: 'frames', index: 0, distance: 0, duration: 600 },
  { phase: 'Hold', group: 'frames', index: 1, distance: 0, duration: 600 },
  { phase: 'Hold', group: 'frames', index: 2, distance: 0, duration: 600 },
  { phase: 'Exit', group: 'exit', index: 0, distance: 6, duration: 80 },
  { phase: 'Exit', group: 'exit', index: 1, distance: 12, duration: 80 },
  { phase: 'Exit', group: 'exit', index: 2, distance: 16, duration: 80 },
  { phase: 'Walk away', group: 'walking', index: 2, distance: 22, duration: 140 },
  { phase: 'Standing', group: 'standing', index: 0, distance: 28, duration: 600 },
] as const;

export function poseName(view: PoseView, spotId: string) {
  const base = view.action === 'sleep' ? `sleep-${view.sleepLength}` : view.facing!;
  return spotId === 'B' && ['up', 'down'].includes(base) ? `${base}-pair` : base;
}

export function sample(
  pose: PoseSequence,
  view: PoseView,
  tick: number,
  mode = 'cycle',
  reduced = false,
) {
  const safeTick = Number.isFinite(tick) ? Math.max(0, Math.floor(tick)) : 0;
  const candidates = CYCLE.filter((candidate) => candidate.group === mode);
  const stage =
    reduced && mode !== 'standing'
      ? CYCLE[6]
      : mode === 'cycle'
        ? CYCLE[safeTick % CYCLE.length]
        : (candidates[safeTick % candidates.length] ?? CYCLE[6]);
  const group = stage.group as keyof Pick<
    PoseSequence,
    'frames' | 'entry' | 'exit' | 'standing' | 'walking' | 'approaching'
  >;
  const frames = pose[group];
  const index =
    ['frames', 'walking', 'approaching', 'standing'].includes(mode) && !reduced
      ? safeTick
      : stage.index;
  const frame = frames[index % frames.length];
  const facing = view.action === 'sleep' ? 'down' : view.facing;
  const direction =
    facing === 'left' ? [-1, 0] : facing === 'right' ? [1, 0] : facing === 'up' ? [0, -1] : [0, 1];
  const distance = mode === 'frames' || (reduced && mode !== 'standing') ? 0 : stage.distance;
  return {
    frame,
    phase: stage.phase,
    duration: stage.duration,
    offset: [direction[0] * distance * (view.flipped ? -1 : 1), direction[1] * distance],
    anchored: distance === 0,
    ring:
      group === 'standing' ||
      group === 'walking' ||
      group === 'approaching' ||
      (group === 'exit' && index >= 1),
  };
}
