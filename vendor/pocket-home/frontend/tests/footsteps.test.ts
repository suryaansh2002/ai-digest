import { describe, expect, it } from 'vitest';
import { FootstepTracker } from '../src/game/footsteps';

describe('local walking cadence', () => {
  it('uses actual distance, with the same cadence across frame rates and direction changes', () => {
    for (const fps of [20, 30, 60, 120]) {
      const steps = new FootstepTracker();
      let cues = 0;
      for (let i = 0; i < fps * 2; i++) cues += Number(steps.advance(56 / fps, 0, 1 / fps, true));
      expect(cues).toBe(7); // 112 real pixels, one cue per 16 pixels.
    }
  });
  it('never counts blocked keys, idling, disabled movement or a teleport', () => {
    const steps = new FootstepTracker();
    steps.advance(5, 0, 0.1, true);
    steps.advance(5, 0, 0.1, true);
    expect(steps.advance(0, 0, 0.1, true)).toBe(false);
    expect(steps.advance(6, 0, 0.1, true)).toBe(false);
    expect(steps.advance(0, 0, 0.1, false)).toBe(false);
    expect(steps.advance(100, 0, 0.1, true)).toBe(false);
    expect(steps.advance(6, 0, 0.1, true)).toBe(false);
  });
  it('discards residual distance on room/scene/menu/preference reset and never emits a slow-frame backlog', () => {
    const steps = new FootstepTracker();
    for (let i = 0; i < 3; i++) expect(steps.advance(5, 0, 0.1, true)).toBe(false);
    steps.reset();
    expect(steps.advance(2, 0, 0.05, true)).toBe(false);
    expect(steps.advance(56, 0, 1, true)).toBe(false);
    expect(steps.advance(Infinity, 0, 0.1, true)).toBe(false);
  });
});
