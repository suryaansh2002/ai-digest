import { useEffect, useState } from 'react';
import { create } from 'zustand';
import { DAILY_POST_LIMIT } from '../lib/streak';
import { toast } from '../features/decorate/editStore';
import { prepareQuestPhoto } from '../lib/image';
import { useSession } from './session';
import { supabase } from './supabase';
import { canMutateHouse, houseScope, READ_ONLY_HINT } from './readiness';
import { acceptFurnitureRoom } from './furnitureContract';

export type QuestPost = {
  id: string;
  room_id: string;
  user_id: string;
  quest_date: string;
  prompt_key: string;
  photo_path: string;
  thumb_path: string | null;
  /** Phone-feed sized image. Absent on posts made before it existed; those fall back to photo_path. */
  feed_path: string | null;
  caption: string | null;
  created_at: string;
};
export type Reaction = { post_id: string; user_id: string; emoji: string };
export const EMOJIS = ['❤️', '😂', '😮', '🥹', '🔥'] as const;

/** Newest first: by day, then by time within the day. Every place that adds a post keeps this order. */
export const byNewest = (a: QuestPost, b: QuestPost) =>
  b.quest_date.localeCompare(a.quest_date) || b.created_at.localeCompare(a.created_at);
export const withPost = (posts: QuestPost[], post: QuestPost): QuestPost[] =>
  posts.some((p) => p.id === post.id) ? posts : [...posts, post].sort(byNewest);

type QuestState = { posts: QuestPost[]; reactions: Reaction[]; loaded: boolean };
export const useQuests = create<QuestState>(() => ({ posts: [], reactions: [], loaded: false }));

export async function fetchQuests(roomId: string) {
  const scope = houseScope();
  const [p, r] = await Promise.all([
    supabase
      .from('quest_posts')
      .select('*')
      .eq('room_id', roomId)
      .order('quest_date', { ascending: false })
      .order('created_at', { ascending: false }),
    supabase.from('reactions').select('*'),
  ]);
  if (!p.error && !r.error && houseScope() === scope && useSession.getState().room?.id === roomId)
    useQuests.setState({
      posts: p.data as QuestPost[],
      reactions: r.data as Reaction[],
      loaded: true,
    });
}

/** Called for realtime changes. A new post from the partner also raises a toast. */
export function onPostInserted(post: QuestPost, myId: string, partnerName: string | undefined) {
  const known = useQuests.getState().posts.some((p) => p.id === post.id);
  if (!known) useQuests.setState((s) => ({ posts: withPost(s.posts, post) }));
  const firstOfTheirDay = !useQuests
    .getState()
    .posts.some(
      (p) => p.id !== post.id && p.user_id === post.user_id && p.quest_date === post.quest_date,
    );
  if (!known && post.user_id !== myId && firstOfTheirDay)
    toast(`${partnerName ?? 'Your partner'} posted today's photo.`);
}

export function onReactionChange(kind: 'INSERT' | 'UPDATE' | 'DELETE', row: Partial<Reaction>) {
  useQuests.setState((s) => {
    const rest = s.reactions.filter(
      (r) => !(r.post_id === row.post_id && r.user_id === row.user_id),
    );
    return { reactions: kind === 'DELETE' ? rest : [...rest, row as Reaction] };
  });
}

function explain(message: string) {
  if (message.includes('daily photo limit'))
    return `That's the limit: ${DAILY_POST_LIMIT} photos a day.`;
  if (message.includes('quest_date must be today'))
    return 'The day just rolled over. Reload and try again.';
  return "Couldn't post that. Check your connection and try again.";
}

export type PostStage = 'preparing' | 'uploading' | 'saving';

/** Shrinks the photo, uploads its three sizes, then records the post. Returns an error message or null. */
export async function postQuest(args: {
  file: Blob;
  caption: string;
  roomId: string;
  userId: string;
  date: string;
  onProgress?: (stage: PostStage) => void;
}): Promise<string | null> {
  const { file, caption, roomId, userId, date, onProgress } = args;
  if (!canMutateHouse(roomId) || useSession.getState().profile?.id !== userId)
    return READ_ONLY_HINT;
  const scope = houseScope();
  onProgress?.('preparing');
  let photo: Blob;
  let feed: Blob;
  let thumb: Blob;
  try {
    ({ photo, feed, thumb } = await prepareQuestPhoto(file));
  } catch {
    return "Couldn't read that photo. Try another one.";
  }
  if (scope !== houseScope() || !canMutateHouse(roomId)) return READ_ONLY_HINT;
  const base = `${roomId}/${userId}/${date}-${crypto.randomUUID()}`;
  const photoPath = `${base}.jpg`;
  const feedPath = `${base}-feed.jpg`;
  const thumbPath = `${base}-thumb.jpg`;
  const bucket = supabase.storage.from('quest-photos');
  onProgress?.('uploading');
  const uploads = await Promise.all([
    bucket.upload(photoPath, photo, { contentType: 'image/jpeg' }),
    bucket.upload(feedPath, feed, { contentType: 'image/jpeg' }),
    bucket.upload(thumbPath, thumb, { contentType: 'image/jpeg' }),
  ]);
  if (uploads.some((u) => u.error)) {
    await bucket.remove([photoPath, feedPath, thumbPath]);
    return "Couldn't upload the photo. Check your connection and try again.";
  }
  onProgress?.('saving');
  const { data, error } = await supabase
    .from('quest_posts')
    .insert({
      room_id: roomId,
      user_id: userId,
      quest_date: date,
      photo_path: photoPath,
      feed_path: feedPath,
      thumb_path: thumbPath,
      caption: caption.trim() || null,
    })
    .select()
    .single();
  if (error) {
    await bucket.remove([photoPath, feedPath, thumbPath]); // don't leave orphaned files behind
    return explain(error.message);
  }
  const post = data as QuestPost;
  if (
    scope !== houseScope() ||
    useSession.getState().room?.id !== roomId ||
    useSession.getState().profile?.id !== userId
  )
    return READ_ONLY_HINT;
  useQuests.setState((s) => ({ posts: withPost(s.posts, post) }));
  // Coins/streak are awarded by a database trigger; pull the new totals right away.
  const { data: room } = await supabase.from('rooms').select('*').eq('id', roomId).single();
  if (
    room &&
    scope === houseScope() &&
    useSession.getState().room?.id === roomId &&
    useSession.getState().profile?.id === userId &&
    acceptFurnitureRoom(room, useSession.getState().room)
  )
    useSession.setState({ room });
  return null;
}

/** One reaction per person per post. Tap the same emoji again to remove it. */
export async function toggleReaction(postId: string, userId: string, emoji: string) {
  if (!canMutateHouse() || useSession.getState().profile?.id !== userId) return;
  const scope = houseScope();
  const mine = useQuests
    .getState()
    .reactions.find((r) => r.post_id === postId && r.user_id === userId);
  if (mine?.emoji === emoji) {
    onReactionChange('DELETE', mine);
    const { error } = await supabase
      .from('reactions')
      .delete()
      .eq('post_id', postId)
      .eq('user_id', userId);
    if (error && scope === houseScope()) onReactionChange('INSERT', mine);
  } else {
    onReactionChange(mine ? 'UPDATE' : 'INSERT', { post_id: postId, user_id: userId, emoji });
    const { error } = mine
      ? await supabase
          .from('reactions')
          .update({ emoji })
          .eq('post_id', postId)
          .eq('user_id', userId)
      : await supabase.from('reactions').insert({ post_id: postId, user_id: userId, emoji });
    if (error && scope === houseScope()) {
      if (mine) onReactionChange('UPDATE', mine);
      else onReactionChange('DELETE', { post_id: postId, user_id: userId });
    }
  }
}

// --- signed URLs: photos are private, so we ask for short-lived links in batches and cache them.
const TTL = 3600;
const cache = new Map<string, { url: string; expires: number }>();

export async function signedUrls(paths: string[]): Promise<Record<string, string>> {
  const now = Date.now();
  const need = paths.filter((p) => !(cache.get(p) && cache.get(p)!.expires > now + 60_000));
  if (need.length) {
    const { data } = await supabase.storage.from('quest-photos').createSignedUrls(need, TTL);
    for (const row of data ?? [])
      if (row.path && row.signedUrl)
        cache.set(row.path, { url: row.signedUrl, expires: now + TTL * 1000 });
  }
  // Never hand back a URL past its expiry (renewal can fail, e.g. offline): it would only 403.
  return Object.fromEntries(
    paths.flatMap((p) => {
      const hit = cache.get(p);
      return hit && hit.expires > now ? [[p, hit.url]] : [];
    }),
  );
}

/** React hook: signed URLs for a list of storage paths (empty until they arrive). */
export function useSignedUrls(paths: string[]): Record<string, string> {
  const [urls, setUrls] = useState<Record<string, string>>({});
  const key = paths.join('|');
  useEffect(() => {
    let live = true;
    if (paths.length) void signedUrls(paths).then((u) => live && setUrls(u));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return urls;
}
