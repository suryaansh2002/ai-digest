import { describe, expect, it, vi } from 'vitest';
import { photoFileName, savePhoto, type SaveEnv } from '../src/lib/savePhoto';

const jpeg = (size = 5, type = 'image/jpeg') => new Blob([new Uint8Array(size)], { type });

function env(overrides: Partial<SaveEnv> = {}, body: Blob | null = jpeg()) {
  const link = {
    click: vi.fn(),
    remove: vi.fn(),
    style: {} as CSSStyleDeclaration,
  } as unknown as HTMLAnchorElement;
  const timers: Array<() => void> = [];
  const made = {
    link,
    timers,
    append: vi.fn(),
    revoke: vi.fn(),
  };
  const base: SaveEnv = {
    fetch: vi.fn(async () => new Response(body, { status: body ? 200 : 500 })),
    navigator: undefined,
    document: {
      createElement: () => link,
      body: { appendChild: made.append },
    } as unknown as SaveEnv['document'],
    url: { createObjectURL: () => 'blob:photo', revokeObjectURL: made.revoke },
    setTimeout: (fn) => timers.push(fn),
  };
  return { env: { ...base, ...overrides }, made };
}

describe('file names', () => {
  it('is the day and the person, lower case, safe in any file system', () => {
    expect(photoFileName('2026-11-03', 'Ada')).toBe('pocket-home-2026-11-03-ada.jpg');
    expect(photoFileName('2026-11-03', 'Mary Ann')).toBe('pocket-home-2026-11-03-mary-ann.jpg');
    expect(photoFileName('2026-11-03', 'Zoë/../x')).toBe('pocket-home-2026-11-03-zoex.jpg');
  });

  it('still works with no name', () => {
    expect(photoFileName('2026-11-03', '')).toBe('pocket-home-2026-11-03.jpg');
    expect(photoFileName('2026-11-03', '🙂')).toBe('pocket-home-2026-11-03.jpg');
  });
});

describe('saving where the browser can share files (phones)', () => {
  it('opens the share sheet with the photo as a named JPEG', async () => {
    const share = vi.fn(async () => undefined);
    const { env: e, made } = env({ navigator: { canShare: () => true, share } });
    expect(await savePhoto('https://x/p.jpg', 'a.jpg', e)).toBe('shared');
    const file = (share.mock.calls[0] as unknown as [{ files: File[] }])[0].files[0];
    expect([file.name, file.type, file.size]).toEqual(['a.jpg', 'image/jpeg', 5]);
    expect(made.link.click).not.toHaveBeenCalled(); // no download as well
  });

  it('treats closing the share sheet as nothing happening, not as an error', async () => {
    const share = vi.fn(async () => {
      throw new DOMException('closed', 'AbortError');
    });
    const { env: e, made } = env({ navigator: { canShare: () => true, share } });
    expect(await savePhoto('u', 'a.jpg', e)).toBe('cancelled');
    expect(made.link.click).not.toHaveBeenCalled();
  });

  it('falls back to a download when sharing is refused (for example the tap was too long ago)', async () => {
    const share = vi.fn(async () => {
      throw new DOMException('no gesture', 'NotAllowedError');
    });
    const { env: e, made } = env({ navigator: { canShare: () => true, share } });
    expect(await savePhoto('u', 'a.jpg', e)).toBe('downloaded');
    expect(made.link.click).toHaveBeenCalledOnce();
  });

  it('asks canShare about the actual file, and downloads when files cannot be shared', async () => {
    const canShare = vi.fn(() => false);
    const share = vi.fn();
    const { env: e, made } = env({ navigator: { canShare, share } });
    expect(await savePhoto('u', 'a.jpg', e)).toBe('downloaded');
    expect(canShare).toHaveBeenCalledWith({ files: [expect.any(File)] });
    expect(share).not.toHaveBeenCalled();
    expect(made.link.click).toHaveBeenCalledOnce();
  });
});

describe('saving as a download (computers and browsers without file sharing)', () => {
  it('clicks a temporary link with the file name, then tidies it up', async () => {
    const { env: e, made } = env();
    expect(await savePhoto('u', 'pocket-home.jpg', e)).toBe('downloaded');
    expect(made.link.href).toBe('blob:photo');
    expect(made.link.download).toBe('pocket-home.jpg');
    expect(made.append).toHaveBeenCalledWith(made.link);
    expect(made.link.remove).toHaveBeenCalled();
    expect(made.revoke).not.toHaveBeenCalled(); // not yet: the browser may still be reading it
    made.timers.forEach((fn) => fn());
    expect(made.revoke).toHaveBeenCalledWith('blob:photo');
  });

  it('names an image type even when the server did not send one', async () => {
    const share = vi.fn(async () => undefined);
    const { env: e } = env(
      { navigator: { canShare: () => true, share } },
      jpeg(5, 'application/octet-stream'),
    );
    await savePhoto('u', 'a.jpg', e);
    expect((share.mock.calls[0] as unknown as [{ files: File[] }])[0].files[0].type).toBe(
      'image/jpeg',
    );
  });
});

describe('when it cannot be saved', () => {
  it('reports a refused or empty download and a network failure', async () => {
    expect(await savePhoto('u', 'a.jpg', env({}, null).env)).toBe('failed');
    expect(await savePhoto('u', 'a.jpg', env({}, jpeg(0)).env)).toBe('failed');
    const offline = env({ fetch: vi.fn(async () => Promise.reject(new TypeError('network'))) });
    expect(await savePhoto('u', 'a.jpg', offline.env)).toBe('failed');
  });

  it('reports failure if the browser refuses to create the download', async () => {
    const { env: e } = env({
      url: {
        createObjectURL: () => {
          throw new Error('no blobs');
        },
        revokeObjectURL: () => undefined,
      },
    });
    expect(await savePhoto('u', 'a.jpg', e)).toBe('failed');
  });
});
