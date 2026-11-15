import { describe, expect, it } from 'vitest';
import raw from '../../docs/issue-21/phase-2/proof.json';
import { CYCLE, poseName, sample, type PoseSequence } from '../art/pose-style-runtime';

const pose = raw.characters.char_05.poses.down as PoseSequence;
const view = { action: 'sit', facing: 'down', flipped: false };
describe('isolated art proof choreography', () => {
  it('includes approach, three short entry/exit frames, held pose and normal movement', () => {
    expect(CYCLE.filter((s) => s.phase === 'Enter').reduce((sum, s) => sum + s.duration, 0)).toBe(
      240,
    );
    expect(CYCLE.filter((s) => s.phase === 'Exit').reduce((sum, s) => sum + s.duration, 0)).toBe(
      240,
    );
    expect(CYCLE.map((s) => s.phase)).toEqual(
      expect.arrayContaining(['Standing', 'Approach', 'Enter', 'Hold', 'Exit', 'Walk away']),
    );
    expect(sample(pose, view, 0).ring).toBe(true);
    expect(sample(pose, view, 6).ring).toBe(false);
    expect(sample(pose, view, 13).ring).toBe(true);
  });
  it('pins final entry to the same frame/origin as the held pose', () => {
    const entry = sample(pose, view, 5),
      held = sample(pose, view, 6);
    expect(entry.frame).toEqual(held.frame);
    expect(entry.offset).toEqual([0, 0]);
    expect(entry.anchored).toBe(true);
  });
  it('stage scrubbing uses the correct entry/exit distance rather than a fixed offset', () => {
    expect(sample(pose, view, 0, 'entry').offset[1]).toBe(12);
    expect(sample(pose, view, 2, 'entry').offset[1]).toBe(0);
    expect(sample(pose, view, 2, 'exit').frame).toEqual(pose.standing[0]);
  });
  it('reduced motion holds still while Stand now remains immediate', () => {
    expect(sample(pose, view, 0, 'cycle', true)).toEqual(sample(pose, view, 99, 'cycle', true));
    expect(sample(pose, view, 0, 'standing', true).phase).toBe('Standing');
    expect(sample(pose, view, 0, 'standing', true).ring).toBe(true);
  });
  it('keeps semantic A/B pose choices stable and mirrors side approach direction', () => {
    expect(poseName(view, 'B')).toBe('down-pair');
    expect(poseName({ action: 'sleep', sleepLength: 'full', flipped: true }, 'B')).toBe(
      'sleep-full',
    );
    const side = { ...view, facing: 'left' };
    expect(sample(pose, side, 1).offset[0]).toBe(-22);
    expect(sample(pose, { ...side, flipped: true }, 1).offset[0]).toBe(22);
  });
  it('covers every current character and both styles with nonempty native transitions', () => {
    expect(Object.keys(raw.characters)).toHaveLength(8);
    expect(new Set(Object.values(raw.characters).map((c) => c.family))).toEqual(
      new Set(['limezu', 'bumblebee']),
    );
    for (const character of Object.values(raw.characters))
      for (const sequence of Object.values(character.poses)) {
        expect(sequence.entry).toHaveLength(3);
        expect(sequence.exit).toHaveLength(3);
        for (const frames of [
          sequence.frames,
          sequence.entry,
          sequence.exit,
          sequence.standing,
          sequence.walking,
          sequence.approaching,
        ])
          for (const f of frames) {
            expect(f.w).toBe(48);
            expect(f.h).toBe(48);
            expect(f.x + f.w).toBeLessThanOrEqual(raw.atlas.width);
            expect(f.y + f.h).toBeLessThanOrEqual(raw.atlas.height);
            expect(f.bounds[2]).toBeGreaterThan(f.bounds[0]);
          }
      }
  });
});
