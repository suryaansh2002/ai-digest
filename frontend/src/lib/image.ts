/** Scale (w, h) down so the longest edge is at most `max`; never scales up. */
export function fitWithin(w: number, h: number, max: number): { w: number; h: number } {
  const longest = Math.max(w, h);
  if (longest <= max) return { w, h };
  const k = max / longest;
  return { w: Math.max(1, Math.round(w * k)), h: Math.max(1, Math.round(h * k)) };
}

/**
 * The three sizes stored for every post. The feed shows the middle one: a phone card is about 1,050
 * device pixels wide, so anything much smaller is stretched and looks soft.
 */
export const PHOTO_VARIANTS = {
  /** Full photo, for the viewer and zoom. */
  full: { edge: 1600, quality: 0.85 },
  /** Feed image, sized for a phone at 3x. */
  feed: { edge: 1080, quality: 0.85 },
  /** Small placeholder shown (blurred) while the feed image loads. */
  thumb: { edge: 400, quality: 0.7 },
} as const;

/** How many times to halve a size before the last draw, so one big jump doesn't alias thin detail. */
export function halvingSteps(from: number, to: number): number {
  let steps = 0;
  let size = from;
  while (size / 2 >= to) {
    size = Math.ceil(size / 2);
    steps++;
  }
  return steps;
}

async function decode(file: Blob): Promise<ImageBitmap> {
  try {
    // 'from-image' applies EXIF rotation, so iPhone photos aren't sideways.
    return await createImageBitmap(file, { imageOrientation: 'from-image' });
  } catch {
    return await createImageBitmap(file);
  }
}

function newCanvas(w: number, h: number): { canvas: HTMLCanvasElement; ctx: CanvasRenderingContext2D } {
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d')!;
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';
  return { canvas, ctx };
}

function encode(bmp: ImageBitmap, maxEdge: number, quality: number): Promise<Blob> {
  const { w, h } = fitWithin(bmp.width, bmp.height, maxEdge);
  let source: CanvasImageSource = bmp;
  let sw = bmp.width;
  let sh = bmp.height;
  // Halve in steps while the source is still more than twice the target.
  for (let i = halvingSteps(Math.max(bmp.width, bmp.height), Math.max(w, h)); i > 0; i--) {
    const nw = Math.max(w, Math.ceil(sw / 2));
    const nh = Math.max(h, Math.ceil(sh / 2));
    const step = newCanvas(nw, nh);
    step.ctx.drawImage(source, 0, 0, nw, nh);
    source = step.canvas;
    sw = nw;
    sh = nh;
  }
  const { canvas, ctx } = newCanvas(w, h);
  ctx.drawImage(source, 0, 0, w, h);
  // Re-encoding through a canvas also drops EXIF/location metadata.
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('Could not encode image'))), 'image/jpeg', quality),
  );
}

/** Full, feed and thumbnail JPEGs from a photo the user picked. */
export async function prepareQuestPhoto(file: Blob): Promise<{ photo: Blob; feed: Blob; thumb: Blob }> {
  const bmp = await decode(file);
  try {
    const { full, feed, thumb } = PHOTO_VARIANTS;
    return {
      photo: await encode(bmp, full.edge, full.quality),
      feed: await encode(bmp, feed.edge, feed.quality),
      thumb: await encode(bmp, thumb.edge, thumb.quality),
    };
  } finally {
    bmp.close();
  }
}
