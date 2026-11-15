import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  HEART_EVERY_S,
  HEART_LIFE_S,
  MAX_HEARTS,
  TogetherFx,
} from '../src/game/entities/TogetherFx';
import * as settings from '../src/lib/settings';

/** Just enough of a Phaser scene to count the objects it is asked to create and destroy. */
function fakeScene() {
  const live = new Set<object>();
  const make = () => {
    const text: Record<string, unknown> = {};
    for (const name of ['setOrigin', 'setDepth', 'setPosition', 'setAlpha'])
      text[name] = () => text;
    text.destroy = () => live.delete(text);
    live.add(text);
    return text;
  };
  return { scene: { add: { text: make } } as never, live };
}
const mid = { x: 100, y: 80 };

afterEach(() => vi.restoreAllMocks());

describe('hearts between two people on the same piece', () => {
  it('floats one up now and then, never more than a few at once', () => {
    vi.spyOn(settings, 'reducedMotion').mockReturnValue(false);
    const { scene, live } = fakeScene();
    const fx = new TogetherFx(scene);
    let most = 0;
    for (let step = 0; step < 600; step++) {
      fx.update(0.1, mid);
      most = Math.max(most, live.size);
    }
    expect(most).toBeGreaterThan(0);
    expect(most).toBeLessThanOrEqual(MAX_HEARTS);
    expect(HEART_LIFE_S / HEART_EVERY_S).toBeLessThanOrEqual(MAX_HEARTS); // so the cap never starves the effect
  });

  it('lets every heart finish and then leaves nothing behind once they are apart', () => {
    vi.spyOn(settings, 'reducedMotion').mockReturnValue(false);
    const { scene, live } = fakeScene();
    const fx = new TogetherFx(scene);
    for (let step = 0; step < 30; step++) fx.update(0.1, mid);
    expect(live.size).toBeGreaterThan(0);
    for (let step = 0; step < 30; step++) fx.update(0.1, null);
    expect(live.size).toBe(0);
    expect(fx.debug()).toEqual({ hearts: 0, still: false });
  });

  it('with reduced motion shows one still heart instead of rising ones', () => {
    vi.spyOn(settings, 'reducedMotion').mockReturnValue(true);
    const { scene, live } = fakeScene();
    const fx = new TogetherFx(scene);
    for (let step = 0; step < 100; step++) fx.update(0.1, mid);
    expect(live.size).toBe(1);
    expect(fx.debug()).toEqual({ hearts: 1, still: true });
    fx.update(0.1, null);
    expect(live.size).toBe(0);
  });

  it('cleans up everything when the room goes away', () => {
    vi.spyOn(settings, 'reducedMotion').mockReturnValue(false);
    const { scene, live } = fakeScene();
    const fx = new TogetherFx(scene);
    for (let step = 0; step < 20; step++) fx.update(0.1, mid);
    fx.destroy();
    expect(live.size).toBe(0);
  });
});
