import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { PHOTO_VARIANTS, fitWithin, halvingSteps, prepareQuestPhoto } from '../src/lib/image';

describe('sizing', () => {
  it('fits the longest edge and never scales up', () => {
    expect(fitWithin(4000, 3000, 1600)).toEqual({ w: 1600, h: 1200 });
    expect(fitWithin(3000, 4000, 1080)).toEqual({ w: 810, h: 1080 });
    expect(fitWithin(800, 600, 1600)).toEqual({ w: 800, h: 600 });
    expect(fitWithin(10_000, 100, 1600)).toEqual({ w: 1600, h: 16 }); // a panorama
    expect(fitWithin(10_000, 1, 1600)).toEqual({ w: 1600, h: 1 }); // never below one pixel
  });

  it('halves in steps only while the source is more than twice the target', () => {
    expect(halvingSteps(1600, 1600)).toBe(0);
    expect(halvingSteps(3000, 1600)).toBe(0);
    expect(halvingSteps(3200, 1600)).toBe(1);
    expect(halvingSteps(4032, 400)).toBe(3);
    expect(halvingSteps(100, 400)).toBe(0);
  });

  it('keeps the feed image big enough for a 3x phone and ordered full > feed > thumbnail', () => {
    const { full, feed, thumb } = PHOTO_VARIANTS;
    expect(feed.edge).toBeGreaterThanOrEqual(1080); // about 350 points wide at 3x
    expect(full.edge).toBeGreaterThan(feed.edge);
    expect(feed.edge).toBeGreaterThan(thumb.edge);
    expect(full.quality).toBeGreaterThanOrEqual(0.85);
    expect(feed.quality).toBeGreaterThanOrEqual(0.85);
  });
});

describe('preparing a photo', () => {
  type Draw = { canvas: { width: number; height: number }; from: unknown; w: number; h: number };
  let draws: Draw[];
  let encoded: { w: number; h: number; type: string; quality: number }[];
  let closed: number;

  beforeEach(() => {
    draws = [];
    encoded = [];
    closed = 0;
    const bitmap = (w: number, h: number) => ({ width: w, height: h, close: () => closed++ });
    vi.stubGlobal(
      'createImageBitmap',
      vi.fn(async () => bitmap(4000, 3000)),
    );
    vi.spyOn(document, 'createElement').mockImplementation(((tag: string) => {
      if (tag !== 'canvas') throw new Error(`unexpected ${tag}`);
      const canvas = {
        width: 0,
        height: 0,
        getContext: () => ({
          imageSmoothingEnabled: false,
          imageSmoothingQuality: 'low',
          drawImage(from: unknown, _x: number, _y: number, w: number, h: number) {
            draws.push({ canvas, from, w, h });
          },
        }),
        toBlob(cb: (b: Blob) => void, type: string, quality: number) {
          encoded.push({ w: canvas.width, h: canvas.height, type, quality });
          cb(new Blob([`${canvas.width}x${canvas.height}`]));
        },
      };
      return canvas as unknown as HTMLCanvasElement;
    }) as typeof document.createElement);
  });
  afterEach(() => vi.restoreAllMocks());

  it('makes the full, feed and thumbnail JPEGs at their sizes and qualities', async () => {
    const out = await prepareQuestPhoto(new Blob(['x']));
    expect(encoded).toEqual([
      { w: 1600, h: 1200, type: 'image/jpeg', quality: 0.85 },
      { w: 1080, h: 810, type: 'image/jpeg', quality: 0.85 },
      { w: 400, h: 300, type: 'image/jpeg', quality: 0.7 },
    ]);
    expect(await out.photo.text()).toBe('1600x1200');
    expect(await out.feed.text()).toBe('1080x810');
    expect(await out.thumb.text()).toBe('400x300');
    expect(closed).toBe(1); // the decoded image is always released
  });

  it('halves a big photo in steps before the last draw for the small sizes', async () => {
    await prepareQuestPhoto(new Blob(['x']));
    // The thumbnail (400 from 4000) needs three halving steps plus the final draw.
    const toThumb = draws.filter((d) => d.canvas.width <= 2000 && d.canvas.width >= 400);
    expect(toThumb.length).toBeGreaterThanOrEqual(4);
    expect(draws.at(-1)).toMatchObject({ w: 400, h: 300 });
  });

  it('applies the camera orientation when decoding and falls back when that is unsupported', async () => {
    const decode = vi.fn(async (_file: Blob, options?: unknown) => {
      if (options) throw new Error('unsupported');
      return { width: 1000, height: 500, close: () => closed++ };
    });
    vi.stubGlobal('createImageBitmap', decode);
    await prepareQuestPhoto(new Blob(['x']));
    expect(decode.mock.calls[0][1]).toEqual({ imageOrientation: 'from-image' });
    expect(decode).toHaveBeenCalledTimes(2);
    expect(encoded[0]).toMatchObject({ w: 1000, h: 500 }); // a small photo is never scaled up
  });

  it('releases the image even when encoding fails', async () => {
    vi.spyOn(document, 'createElement').mockImplementation((() => ({
      width: 0,
      height: 0,
      getContext: () => ({ drawImage: () => undefined }),
      toBlob: (cb: (b: Blob | null) => void) => cb(null),
    })) as unknown as typeof document.createElement);
    await expect(prepareQuestPhoto(new Blob(['x']))).rejects.toThrow('Could not encode image');
    expect(closed).toBe(1);
  });
});
