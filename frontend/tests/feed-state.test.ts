import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fetchQuests, onPostInserted, toggleReaction, useQuests } from '../src/data/quests';
import { supabase } from '../src/data/supabase';
import { useToast } from '../src/features/decorate/editStore';
import { makePost } from './fixtures/data';
import { makeProfile, makeRoom } from './fixtures/room';
import { seedAreas } from './fixtures/areas';
import { useAreas } from '../src/data/areas';
import { useSession } from '../src/data/session';
import { useOnline } from '../src/lib/online';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

beforeEach(() => {
  useSession.setState({
    status: 'ready',
    profile: makeProfile({ id: 'me' }),
    room: makeRoom(),
    fromSnapshot: false,
  });
  seedAreas();
  useAreas.setState({ userId: 'me' });
  useOnline.setState({ online: true });
  vi.useFakeTimers();
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: null }, error: null });
});

describe('feed loading and partner notices', () => {
  it('loads posts newest first and fetches the member-visible reactions', async () => {
    const post = makePost();
    const reaction = { post_id: post.id, user_id: 'partner', emoji: '🔥' };
    const calls = mockHttp(({ url }) =>
      jsonResponse(url.pathname.endsWith('/quest_posts') ? [post] : [reaction]),
    );
    await fetchQuests(post.room_id);
    expect(useQuests.getState()).toMatchObject({
      posts: [post],
      reactions: [reaction],
      loaded: true,
    });
    expect(calls[0].url.searchParams.get('room_id')).toBe(`eq.${post.room_id}`);
    expect(calls[0].url.searchParams.get('order')).toBe('quest_date.desc,created_at.desc');
  });

  it('preserves the feed if loading reactions fails', async () => {
    const post = makePost();
    useQuests.setState({ posts: [post], loaded: true });
    mockHttp(({ url }) => (url.pathname.endsWith('/reactions') ? apiError() : jsonResponse([])));
    await fetchQuests(post.room_id);
    expect(useQuests.getState()).toMatchObject({ posts: [post], loaded: true });
  });

  it('notifies only for a new partner’s first photo of the day', () => {
    const first = makePost({ user_id: 'partner' });
    onPostInserted(first, 'me', 'Bo');
    expect(useToast.getState().message).toBe("Bo posted today's photo.");
    useToast.setState({ message: null });
    onPostInserted(first, 'me', 'Bo');
    onPostInserted({ ...first, id: 'second-photo' }, 'me', 'Bo');
    expect(useToast.getState().message).toBeNull();
    expect(useQuests.getState().posts).toHaveLength(2);
  });

  it('keeps newest first whatever order posts arrive in', () => {
    const older = makePost({ id: 'older', created_at: '2026-10-31T01:00:00Z' });
    const newer = makePost({ id: 'newer', created_at: '2026-10-31T09:00:00Z' });
    const yesterday = makePost({
      id: 'yesterday',
      quest_date: '2026-10-30',
      created_at: '2026-10-30T23:00:00Z',
    });
    onPostInserted(newer, 'me', 'Bo');
    onPostInserted(yesterday, 'me', 'Bo');
    onPostInserted(older, 'me', 'Bo'); // arrives last but was posted first
    expect(useQuests.getState().posts.map((p) => p.id)).toEqual(['newer', 'older', 'yesterday']);
  });

  it('never lists the same post twice', () => {
    const post = makePost();
    onPostInserted(post, 'me', 'Bo');
    onPostInserted({ ...post }, 'me', 'Bo');
    expect(useQuests.getState().posts).toHaveLength(1);
  });

  it('does not show a partner toast for the current user’s own post', () => {
    const post = makePost();
    onPostInserted(post, post.user_id, 'Bo');
    expect(useToast.getState().message).toBeNull();
  });
});

describe('optimistic reactions', () => {
  it.each(['add', 'replace', 'remove'] as const)(
    'keeps a successful reaction %s',
    async (operation) => {
      const initial = { post_id: 'post-1', user_id: 'me', emoji: '🔥' };
      const other = { post_id: 'other-post', user_id: 'partner', emoji: '🔥' };
      useQuests.setState({ reactions: operation === 'add' ? [other] : [other, initial] });
      const response = deferred<Response>();
      const calls = mockHttp(() => response.promise);
      const emoji = operation === 'replace' ? '😂' : '🔥';
      const pending = toggleReaction(initial.post_id, initial.user_id, emoji);
      expect(useQuests.getState().reactions).toEqual(
        operation === 'remove' ? [other] : [other, { ...initial, emoji }],
      );
      response.resolve(new Response(null, { status: 204 }));
      await pending;
      expect(calls[0].method).toBe({ add: 'POST', replace: 'PATCH', remove: 'DELETE' }[operation]);
      expect(useQuests.getState().reactions).toEqual(
        operation === 'remove' ? [other] : [other, { ...initial, emoji }],
      );
    },
  );

  it.each(['add', 'replace', 'remove'] as const)(
    'rolls back a rejected reaction %s without changing other posts',
    async (operation) => {
      const initial = { post_id: 'post-1', user_id: 'me', emoji: '🔥' };
      const other = { post_id: 'other-post', user_id: 'partner', emoji: '🔥' };
      const before = operation === 'add' ? [other] : [other, initial];
      useQuests.setState({ reactions: before });
      mockHttp(() => apiError());
      await toggleReaction(initial.post_id, initial.user_id, operation === 'replace' ? '😂' : '🔥');
      expect(useQuests.getState().reactions).toEqual(before);
    },
  );
});
