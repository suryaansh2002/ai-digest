/** Scale (w, h) down so the longest edge is at most `max`; never scales up. */
export function fitWithin(w: number, h: number, max: number): { w: number; h: number } {
  const longest = Math.max(w, h);
  if (longest <= max) return { w, h };
  const k = max / longest;
  return { w: Math.max(1, Math.round(w * k)), h: Math.max(1, Math.round(h * k)) };
}

async function decode(file: Blob): Promise<ImageBitmap> {
  try {
    // 'from-image' applies EXIF rotation, so iPhone photos aren't sideways.
    return await createImageBitmap(file, { imageOrientation: 'from-image' });
  } catch {
    return await createImageBitmap(file);
  }
}

function encode(bmp: ImageBitmap, maxEdge: number, quality: number): Promise<Blob> {
  const { w, h } = fitWithin(bmp.width, bmp.height, maxEdge);
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d')!;
  ctx.drawImage(bmp, 0, 0, w, h);
  // Re-encoding through a canvas also drops EXIF/location metadata.
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('Could not encode image'))), 'image/jpeg', quality),
  );
}

/** Full-size (max 1600px) and thumbnail (max 400px) JPEGs from a photo the user picked. */
export async function prepareQuestPhoto(file: Blob): Promise<{ photo: Blob; thumb: Blob }> {
  const bmp = await decode(file);
  try {
    return { photo: await encode(bmp, 1600, 0.8), thumb: await encode(bmp, 400, 0.7) };
  } finally {
    bmp.close();
  }
}
