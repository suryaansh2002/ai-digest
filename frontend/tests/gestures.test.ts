import { describe, expect, it } from 'vitest';
import {
  DISMISS_DISTANCE_PX,
  DOUBLE_TAP_MS,
  MAX_SCALE,
  clampPan,
  dismissOpacity,
  distance,
  fittedSize,
  isDoubleTap,
  isMostlyVertical,
  isTap,
  isZoomed,
  midpoint,
  pinchScale,
  shouldDismiss,
} from '../src/lib/gestures';

describe('pinching', () => {
  it('measures and centres two fingers', () => {
    expect(distance({ x: 0, y: 0 }, { x: 3, y: 4 })).toBe(5);
    expect(midpoint({ x: 0, y: 10 }, { x: 10, y: 30 })).toEqual({ x: 5, y: 20 });
  });

  it('scales with the distance between the fingers, within the limits', () => {
    expect(pinchScale(1, 100, 200)).toBe(2);
    expect(pinchScale(2, 200, 100)).toBe(1);
    expect(pinchScale(1, 100, 1000)).toBe(MAX_SCALE);
    expect(pinchScale(1, 100, 10)).toBe(1); // never smaller than the fitted photo
    expect(pinchScale(2.5, 0, 50)).toBe(2.5); // fingers on the same spot: no change, no divide by zero
  });

  it('calls a barely-zoomed photo not zoomed', () => {
    expect(isZoomed(1)).toBe(false);
    expect(isZoomed(1.01)).toBe(false);
    expect(isZoomed(1.5)).toBe(true);
  });
});

describe('panning a zoomed photo', () => {
  const box = { w: 400, h: 800 };
  const content = { w: 400, h: 300 }; // a landscape photo fitted to the width

  it('allows movement only as far as the photo overflows the box', () => {
    // At 2x the photo is 800 wide in a 400 box: 200 either way. Vertically 600 in 800: none.
    expect(clampPan({ x: 500, y: 90 }, 2, box, content)).toEqual({ x: 200, y: 0 });
    expect(clampPan({ x: -500, y: -90 }, 2, box, content)).toEqual({ x: -200, y: 0 });
    expect(clampPan({ x: 50, y: 0 }, 2, box, content)).toEqual({ x: 50, y: 0 });
  });

  it('allows no movement when the photo is not bigger than the box', () => {
    expect(clampPan({ x: 99, y: 99 }, 1, box, content)).toEqual({ x: 0, y: 0 });
  });

  it('allows vertical movement for a tall photo', () => {
    expect(clampPan({ x: 0, y: 900 }, 2, { w: 400, h: 800 }, { w: 300, h: 800 }).y).toBe(400);
  });
});

describe('taps', () => {
  it('tells a double tap from two separate taps', () => {
    const first = { t: 1000, x: 100, y: 100 };
    expect(isDoubleTap(null, first)).toBe(false);
    expect(isDoubleTap(first, { t: 1000 + DOUBLE_TAP_MS, x: 110, y: 95 })).toBe(true);
    expect(isDoubleTap(first, { t: 1000 + DOUBLE_TAP_MS + 1, x: 100, y: 100 })).toBe(false); // too slow
    expect(isDoubleTap(first, { t: 1100, x: 200, y: 100 })).toBe(false); // too far apart
  });

  it('counts only short, still touches as taps', () => {
    expect(isTap(3, 120)).toBe(true);
    expect(isTap(30, 120)).toBe(false); // it was a drag
    expect(isTap(2, 900)).toBe(false); // it was a press
  });
});

describe('swiping down to close', () => {
  it('closes after a long, mostly vertical drag of a photo that is not zoomed', () => {
    expect(shouldDismiss(5, DISMISS_DISTANCE_PX, 1)).toBe(true);
    expect(shouldDismiss(5, DISMISS_DISTANCE_PX - 1, 1)).toBe(false);
    expect(shouldDismiss(120, 130, 1)).toBe(false); // diagonal: probably a swipe to the next photo
    expect(shouldDismiss(0, 300, 2)).toBe(false); // zoomed: dragging pans instead
    expect(shouldDismiss(0, -300, 1)).toBe(false); // upwards never closes
  });

  it('fades the backdrop as you drag, but not completely', () => {
    expect(dismissOpacity(0)).toBe(1);
    expect(dismissOpacity(-50)).toBe(1);
    expect(dismissOpacity(200)).toBeCloseTo(0.5);
    expect(dismissOpacity(2000)).toBe(0.35);
  });

  it('separates vertical drags (the viewer) from horizontal ones (the swipe between photos)', () => {
    expect(isMostlyVertical(2, 30)).toBe(true);
    expect(isMostlyVertical(30, 2)).toBe(false);
    expect(isMostlyVertical(20, 22)).toBe(false);
  });
});

describe('fitting a photo in the screen', () => {
  it('fits without cropping, keeping the proportions', () => {
    expect(fittedSize({ w: 4000, h: 3000 }, { w: 400, h: 800 })).toEqual({ w: 400, h: 300 });
    expect(fittedSize({ w: 3000, h: 4000 }, { w: 400, h: 800 })).toEqual({
      w: 400,
      h: 533.3333333333334,
    });
    expect(fittedSize({ w: 100, h: 100 }, { w: 400, h: 300 })).toEqual({ w: 300, h: 300 });
  });

  it('uses the whole box until the photo has loaded and its size is known', () => {
    expect(fittedSize({ w: 0, h: 0 }, { w: 400, h: 800 })).toEqual({ w: 400, h: 800 });
  });
});
