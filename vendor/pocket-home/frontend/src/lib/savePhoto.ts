/** How a save ended. 'shared' means the system share sheet took it (Save Image is one of its choices). */
export type SaveOutcome = 'shared' | 'downloaded' | 'cancelled' | 'failed';

/** The browser features saving needs, injectable so every branch can be tested without a real phone. */
export type SaveEnv = {
  fetch: typeof fetch;
  navigator: Pick<Navigator, 'canShare' | 'share'> | undefined;
  document: Pick<Document, 'createElement' | 'body'>;
  url: Pick<typeof URL, 'createObjectURL' | 'revokeObjectURL'>;
  setTimeout: (fn: () => void, ms: number) => unknown;
};

const realEnv = (): SaveEnv => ({
  fetch: (...args) => fetch(...args),
  navigator: typeof navigator === 'undefined' ? undefined : navigator,
  document,
  url: URL,
  setTimeout: (fn, ms) => window.setTimeout(fn, ms),
});

/** `pocket-home-2026-11-03-ada.jpg`: the day it was taken and who took it, safe in any file system. */
export function photoFileName(questDate: string, author: string): string {
  const who = author
    .normalize('NFKD')
    .replace(/[^\w\s-]/g, '')
    .trim()
    .toLowerCase()
    .replace(/\s+/g, '-');
  return `pocket-home-${questDate}${who ? `-${who}` : ''}.jpg`;
}

/**
 * Saves a photo to the phone. Where the browser can share files (iPhone, Android) the system share sheet
 * opens with the photo, and "Save Image" puts it straight into Photos. Everywhere else it downloads as a
 * normal file. Cancelling the sheet is not an error.
 */
export async function savePhoto(
  url: string,
  name: string,
  env: SaveEnv = realEnv(),
): Promise<SaveOutcome> {
  let file: File;
  try {
    const response = await env.fetch(url);
    if (!response.ok) return 'failed';
    const blob = await response.blob();
    if (blob.size === 0) return 'failed';
    file = new File([blob], name, { type: blob.type.startsWith('image/') ? blob.type : 'image/jpeg' });
  } catch {
    return 'failed';
  }

  const nav = env.navigator;
  if (nav?.share && nav.canShare?.({ files: [file] })) {
    try {
      await nav.share({ files: [file] });
      return 'shared';
    } catch (error) {
      if ((error as { name?: string })?.name === 'AbortError') return 'cancelled';
      // Sharing was refused (for example the tap was too long ago): fall back to a plain download.
    }
  }

  try {
    const link = env.document.createElement('a');
    const href = env.url.createObjectURL(file);
    link.href = href;
    link.download = name;
    link.rel = 'noopener';
    link.style.display = 'none';
    env.document.body.appendChild(link);
    link.click();
    link.remove();
    env.setTimeout(() => env.url.revokeObjectURL(href), 10_000);
    return 'downloaded';
  } catch {
    return 'failed';
  }
}
