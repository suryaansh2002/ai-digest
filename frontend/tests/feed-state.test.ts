import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fetchQuests, onPostInserted, toggleReaction, useQuests } from '../src/data/quests';
import { supabase } from '../src/data/supabase';
import { useToast } from '../src/features/decorate/editStore';
import { makePost } from './fixtures/data';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

beforeEach(() => {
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
