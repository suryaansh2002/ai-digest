import { TILE_SIZE, WALK_SPEED } from './config';

/** Consume only actual local walking after collision checks. No timers or audio ownership here. */
export class FootstepTracker {
  private distance = 0;
  reset() {
    this.distance = 0;
  }
  advance(dx: number, dy: number, dt: number, enabled: boolean): boolean {
    const travelled = Math.hypot(dx, dy);
    // Reject pauses/corrections and discard residual distance across disabled/idle periods.
    // Existing tap walking can correct both axes on its first, off-centre step.
    if (
      !enabled ||
      !Number.isFinite(travelled) ||
      !Number.isFinite(dt) ||
      dt <= 0 ||
      dt > 0.1 ||
      travelled === 0 ||
      travelled > WALK_SPEED * dt * 1.5 + 0.001
    ) {
      this.reset();
      return false;
    }
    this.distance += travelled;
    if (this.distance < TILE_SIZE) return false;
    this.distance %= TILE_SIZE;
    return true; // At most one cue; never replay a backlog after a slow frame.
  }
}
