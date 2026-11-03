import { useMemo, useState } from 'react';
import { useQuests, useSignedUrls } from '../../data/quests';
import { useSession } from '../../data/session';
import { dateInTz, dayLabel } from '../../lib/date';
import { REVEAL_AFTER_POSTING } from '../../lib/flags';
import { openTab } from '../../lib/navigation';
import { PhotoGallery } from './PhotoGallery';
import { PostCard } from './PostCard';

export function FeedPage() {
  const { room, profile, members } = useSession();
  const { posts, loaded } = useQuests();
  const [openId, setOpenId] = useState<string | null>(null);
  const today = dateInTz(room?.timezone ?? 'UTC');
  const iPostedToday = posts.some((p) => p.user_id === profile?.id && p.quest_date === today);

  // Optionally hide the partner's photo for today until I've posted mine.
  const visible = posts.filter((p) => !(REVEAL_AFTER_POSTING && p.quest_date === today && p.user_id !== profile?.id && !iPostedToday));
  const days = useMemo(() => {
    const m = new Map<string, typeof posts>();
    for (const p of visible) m.set(p.quest_date, [...(m.get(p.quest_date) ?? []), p]);
    return [...m.entries()]; // posts are already newest first
  }, [visible]);
  // The sharp image (the phone-feed size, or the full photo for posts from before it existed) and the
  // small placeholder that shows blurred until it has loaded.
  const sharpPath = (p: (typeof posts)[number]) => p.feed_path ?? p.photo_path;
  const urls = useSignedUrls(visible.flatMap((p) => [sharpPath(p), p.thumb_path].filter((x): x is string => Boolean(x))));
  const partner = members.find((m) => m.id !== profile?.id);
  const partnerPostedToday = posts.some((p) => p.user_id === partner?.id && p.quest_date === today);
  const lockedByReveal = REVEAL_AFTER_POSTING && !iPostedToday && partnerPostedToday;

  return (
    <div className="h-full overflow-y-auto px-4 pb-6">
      <h1 className="py-2 font-pixel text-2xl">Feed</h1>
      {!loaded ? (
        <p className="font-pixel">Loading...</p>
      ) : days.length === 0 && !lockedByReveal ? (
        <p className="pixel-panel p-4 text-sm">No photos yet. Today's quest is waiting.</p>
      ) : (
        <>
          {lockedByReveal && (
            <section className="pixel-panel mb-5 space-y-2 p-4 text-sm" aria-label="Photo waiting for you">
              <p className="font-pixel text-lg">{partner?.display_name ?? 'Your partner'} posted today's photo</p>
              <p>Post yours to see it.</p>
              <button className="pixel-btn" onClick={() => openTab('quests')}>
                Take your photo
              </button>
            </section>
          )}
          {days.map(([date, list]) => (
            <section key={date} className="mb-5">
              <h2 className="mb-2 font-pixel text-lg text-butter">{dayLabel(date, today)}</h2>
              <div className="grid gap-3 sm:grid-cols-2">
                {list.map((p) => (
                  <PostCard
                    key={p.id}
                    post={p}
                    imageUrl={urls[sharpPath(p)]}
                    thumbUrl={p.thumb_path ? urls[p.thumb_path] : undefined}
                    onOpen={() => setOpenId(p.id)}
                  />
                ))}
              </div>
            </section>
          ))}
        </>
      )}
      {openId && <PhotoGallery posts={days.flatMap(([, list]) => list)} startId={openId} onClose={() => setOpenId(null)} />}
    </div>
  );
}
