import { useMemo } from 'react';
import { useQuests, useSignedUrls } from '../../data/quests';
import { useSession } from '../../data/session';
import { dateInTz, dayLabel } from '../../lib/date';
import { REVEAL_AFTER_POSTING } from '../../lib/flags';
import { PostCard } from './PostCard';

export function FeedPage() {
  const { room, profile } = useSession();
  const { posts, loaded } = useQuests();
  const today = dateInTz(room?.timezone ?? 'UTC');
  const iPostedToday = posts.some((p) => p.user_id === profile?.id && p.quest_date === today);

  // Optionally hide the partner's photo for today until I've posted mine.
  const visible = posts.filter((p) => !(REVEAL_AFTER_POSTING && p.quest_date === today && p.user_id !== profile?.id && !iPostedToday));
  const days = useMemo(() => {
    const m = new Map<string, typeof posts>();
    for (const p of visible) m.set(p.quest_date, [...(m.get(p.quest_date) ?? []), p]);
    return [...m.entries()]; // posts are already newest first
  }, [visible]);
  const urls = useSignedUrls(visible.map((p) => p.thumb_path ?? p.photo_path));

  return (
    <div className="h-full overflow-y-auto px-4 pb-6">
      <h1 className="py-2 font-pixel text-2xl">Feed</h1>
      {!loaded ? (
        <p className="font-pixel">Loading...</p>
      ) : days.length === 0 ? (
        <p className="pixel-panel p-4 text-sm">No photos yet. Today's quest is waiting.</p>
      ) : (
        days.map(([date, list]) => (
          <section key={date} className="mb-5">
            <h2 className="mb-2 font-pixel text-lg text-butter">{dayLabel(date, today)}</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              {list.map((p) => (
                <PostCard key={p.id} post={p} thumbUrl={urls[p.thumb_path ?? p.photo_path]} />
              ))}
            </div>
          </section>
        ))
      )}
    </div>
  );
}
