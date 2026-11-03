import { MOVE_SEND_INTERVAL_MS } from './config';

export type Dir = 'right' | 'up' | 'left' | 'down';
export type Anim = 'idle' | 'run';

export type MovePacket = {
  user_id: string;
  x: number;
  y: number;
  dir: Dir;
  anim: Anim;
  t: number;
  area_id?: string | null;
  view_epoch?: string;
};

export function dirFromVector(dx: number, dy: number, fallback: Dir): Dir {
  if (dx === 0 && dy === 0) return fallback;
  if (Math.abs(dx) > Math.abs(dy)) return dx > 0 ? 'right' : 'left';
  return dy > 0 ? 'down' : 'up';
}

/** Moves `cur` toward `target` by at most `maxStep`. */
export function stepToward(cur: number, target: number, maxStep: number) {
  const d = target - cur;
  return Math.abs(d) <= maxStep ? target : cur + Math.sign(d) * maxStep;
}

/** Smoothly eases toward the latest network position; frame-rate independent. */
export function easeToward(cur: number, target: number, dtSeconds: number, rate = 12) {
  return cur + (target - cur) * Math.min(1, dtSeconds * rate);
}

/** Send when something changed and we're not over the rate limit. */
export function shouldSendMove(
  prev: Pick<MovePacket, 'x' | 'y' | 'dir' | 'anim'> | null,
  next: Pick<MovePacket, 'x' | 'y' | 'dir' | 'anim'>,
  nowMs: number,
  lastSentMs: number,
) {
  if (nowMs - lastSentMs < MOVE_SEND_INTERVAL_MS) return false;
  if (!prev) return true;
  return prev.x !== next.x || prev.y !== next.y || prev.dir !== next.dir || prev.anim !== next.anim;
}

/** Drops out-of-order packets using their timestamps. */
export function isNewerPacket(lastT: number, t: number) {
  return t > lastT;
}
