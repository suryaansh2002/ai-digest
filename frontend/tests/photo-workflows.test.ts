import { beforeEach, describe, expect, it, vi } from 'vitest';
import { postQuest, signedUrls, useQuests } from '../src/data/quests';
import { useSession } from '../src/data/session';
import { supabase } from '../src/data/supabase';
import * as image from '../src/lib/image';
import { makePost } from './fixtures/data';
import { makeProfile, makeRoom } from './fixtures/room';
import { seedAreas } from './fixtures/areas';
import { useOnline } from '../src/lib/online';
import { apiError, jsonResponse, mockHttp } from './support/http';

const room = makeRoom();
const profile = makeProfile();
const args = () => ({
  file: new Blob(['original']),
  caption: '  A moment  ',
  roomId: room.id,
  userId: profile.id,
  date: '2026-10-31',
});

beforeEach(() => {
  useSession.setState({ status: 'ready', room, profile, fromSnapshot: false });
  seedAreas();
  useOnline.setState({ online: true });
  vi.useFakeTimers();
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: null }, error: null });
  vi.spyOn(image, 'prepareQuestPhoto').mockResolvedValue({
    photo: new Blob(['photo']),
    feed: new Blob(['feed']),
    thumb: new Blob(['thumb']),
  });
});

describe('photo submission', () => {
  it('compresses, uploads all three sizes, trims the caption, records the post and refreshes coins', async () => {
    const post = makePost({ caption: 'A moment' });
    useSession.setState({ room });
    const calls = mockHttp(({ url, method }) => {
      if (url.pathname.includes('/storage/v1/object/')) return jsonResponse({ Key: 'uploaded' });
      if (url.pathname.endsWith('/quest_posts') && method === 'POST')
        return jsonResponse(post, 201);
      if (url.pathname.endsWith('/rooms')) return jsonResponse({ ...room, coins: 210 });
      throw new Error(`Unexpected request: ${method} ${url}`);
    });
    const input = args();
    expect(await postQuest(input)).toBeNull();
    expect(image.prepareQuestPhoto).toHaveBeenCalledWith(input.file);
    const uploads = calls.filter((c) => c.url.pathname.includes('/storage/v1/object/'));
    expect(uploads).toHaveLength(3);
    expect(
      uploads.every((c) =>
        c.url.pathname.includes(`/quest-photos/${room.id}/${profile.id}/2026-10-31-`),
      ),
    ).toBe(true);
    expect(uploads.map((c) => c.url.pathname.replace(/.*\/2026-10-31-[0-9a-f-]{36}/, ''))).toEqual(
      expect.arrayContaining(['.jpg', '-feed.jpg', '-thumb.jpg']),
    );
    expect(calls.find((c) => c.url.pathname.endsWith('/quest_posts'))?.body).toMatchObject({
      room_id: room.id,
      user_id: profile.id,
      quest_date: '2026-10-31',
      caption: 'A moment',
      photo_path: expect.stringMatching(/\.jpg$/),
      feed_path: expect.stringMatching(/-feed\.jpg$/),
      thumb_path: expect.stringMatching(/-thumb\.jpg$/),
    });
    expect(useQuests.getState().posts).toEqual([post]);
    expect(useSession.getState().room?.coins).toBe(210);
  });

  it('does not contact storage when image preparation fails', async () => {
    vi.mocked(image.prepareQuestPhoto).mockRejectedValue(new Error('invalid image'));
    expect(await postQuest(args())).toBe("Couldn't read that photo. Try another one.");
    expect(fetch).not.toHaveBeenCalled();
    expect(useQuests.getState().posts).toEqual([]);
  });

  it.each([1, 2, 3])(
    'attempts cleanup and avoids inserting a post when upload %s fails',
    async (failedUpload) => {
      let uploaded = 0;
      const calls = mockHttp(({ method }) => {
        if (method === 'DELETE') return jsonResponse([]);
        uploaded++;
        return uploaded === failedUpload
          ? apiError('upload refused')
          : jsonResponse({ Key: 'uploaded' });
      });
      expect(await postQuest(args())).toContain("Couldn't upload the photo");
      expect(uploaded).toBe(3); // the three uploads run together; any one failing cleans up all
      expect(calls.at(-1)?.method).toBe('DELETE');
      expect(calls.at(-1)?.body).toMatchObject({
        prefixes: [
          expect.stringMatching(/\.jpg$/),
          expect.stringMatching(/-feed\.jpg$/),
          expect.stringMatching(/-thumb\.jpg$/),
        ],
      });
      expect(calls.some((c) => c.url.pathname.endsWith('/quest_posts'))).toBe(false);
      expect(useQuests.getState().posts).toEqual([]);
    },
  );

  it.each([
    ['daily photo limit reached', "That's the limit: 5 photos a day."],
    [
      'quest_date must be today in the room timezone',
      'The day just rolled over. Reload and try again.',
    ],
    ['permission denied', "Couldn't post that. Check your connection and try again."],
  ])('cleans uploaded files and reports a rejected post: %s', async (message, expected) => {
    const calls = mockHttp(({ url, method }) => {
      if (url.pathname.endsWith('/quest_posts')) return apiError(message);
      return jsonResponse(method === 'DELETE' ? [] : { Key: 'uploaded' });
    });
    expect(await postQuest(args())).toBe(expected);
    expect(calls.at(-1)?.method).toBe('DELETE');
    expect(useQuests.getState().posts).toEqual([]);
    expect(calls.some((c) => c.url.pathname.endsWith('/rooms'))).toBe(false);
  });

  it('does not duplicate a post already delivered by realtime', async () => {
    const post = makePost();
    useQuests.setState({ posts: [post] });
    mockHttp(({ url }) => {
      if (url.pathname.endsWith('/quest_posts')) return jsonResponse(post, 201);
      if (url.pathname.endsWith('/rooms')) return jsonResponse(room);
      return jsonResponse({ Key: 'uploaded' });
    });
    expect(await postQuest({ ...args(), caption: '   ' })).toBeNull();
    expect(useQuests.getState().posts).toEqual([post]);
  });
});

describe('private photo URL cache', () => {
  it('reuses an unexpired signed URL without another storage request', async () => {
    const path = 'cache/reuse.jpg';
    const calls = mockHttp(() =>
      jsonResponse([{ path, signedURL: '/object/sign/reuse.jpg?token=test' }]),
    );
    const first = await signedUrls([path]);
    expect(first[path]).toContain('token=test');
    expect(await signedUrls([path])).toEqual(first);
    expect(calls).toHaveLength(1);
    expect(calls[0].body).toEqual({ paths: [path], expiresIn: 3600 });
  });

  it('renews a cached link before its expiry', async () => {
    const path = 'cache/renew.jpg';
    let n = 0;
    const calls = mockHttp(() =>
      jsonResponse([{ path, signedURL: `/object/sign/renew.jpg?token=${++n}` }]),
    );
    const first = await signedUrls([path]);
    vi.setSystemTime(Date.now() + 3541_000);
    const renewed = await signedUrls([path]);
    expect(renewed[path]).not.toBe(first[path]);
    expect(calls).toHaveLength(2);
  });

  // REG-002 (fixed): see docs/TESTING_DEFECTS.md.
  it('[REG-002] does not return an expired URL when renewal fails', async () => {
    const path = 'cache/expired.jpg';
    mockHttp(() => jsonResponse([{ path, signedURL: '/object/sign/expired.jpg?token=old' }]));
    await signedUrls([path]);
    vi.setSystemTime(Date.now() + 3601_000);
    mockHttp(() => apiError());
    expect(await signedUrls([path])).toEqual({});
  });
});
