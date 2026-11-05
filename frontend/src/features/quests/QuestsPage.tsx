import { useHouseWritable } from '../../data/readiness';
import { useEffect, useRef, useState } from 'react';
import { postQuest, useQuests, type PostStage } from '../../data/quests';
import { useSession } from '../../data/session';
import { dateInTz } from '../../lib/date';
import { DAILY_POST_LIMIT, displayStreak } from '../../lib/streak';
import { toast } from '../decorate/editStore';
import { beginInteraction } from '../../lib/interaction';
import { Composer } from './Composer';

/** How long the +coins moment stays on screen. */
export const REWARD_BURST_MS = 1500;

export function QuestsPage() {
  const { room, profile, members } = useSession();
  const posts = useQuests((s) => s.posts);
  const camera = useRef<HTMLInputElement>(null);
  const library = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [burst, setBurst] = useState<number | null>(null);
  const online = useHouseWritable();

  const today = dateInTz(room?.timezone ?? 'UTC');
  const myCount = posts.filter((p) => p.user_id === profile?.id && p.quest_date === today).length;
  const partner = members.find((m) => m.id !== profile?.id);
  const partnerPosted = posts.some((p) => p.user_id === partner?.id && p.quest_date === today);
  const streak = room ? displayStreak(room.streak_count, room.last_streak_date, today) : 0;
  useEffect(() => {
    if (burst === null) return;
    const timer = setTimeout(() => setBurst(null), REWARD_BURST_MS);
    return () => clearTimeout(timer);
  }, [burst]);

  if (!room || !profile) return null;

  async function submit(
    caption: string,
    onProgress: (stage: PostStage) => void,
  ): Promise<string | null> {
    if (!file || !room || !profile) return null;
    const sound = beginInteraction();
    const err = await postQuest({
      file,
      caption,
      roomId: room.id,
      userId: profile.id,
      date: today,
      onProgress,
    });
    if (err) {
      sound('action.reject');
      return err;
    }
    sound('photo.post');
    setFile(null);
    const coins = myCount > 0 ? 0 : partnerPosted ? 30 : 10;
    if (coins > 0) setBurst(coins);
    toast(
      myCount > 0
        ? "Added! Extra photos don't earn coins."
        : partnerPosted
          ? 'Posted! +30 coins, and your streak grows.'
          : 'Posted! +10 coins. +20 more when they post too.',
    );
    return null;
  }

  const pick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const picked = e.target.files?.[0];
    if (picked) setFile(picked);
    e.target.value = '';
  };

  return (
    <div className="relative h-full overflow-y-auto px-4 pb-6">
      <h1 className="py-2 font-pixel text-2xl">Quests</h1>
      <section className="pixel-panel space-y-3 p-4" aria-label="Today's photo">
        <p className="flex items-center justify-between text-xs">
          <span>Today's photo</span>
          <span className="font-pixel text-base">🔥 {streak}-day streak</span>
        </p>
        <p className="font-pixel text-2xl leading-tight">Share a photo from your day</p>
        <p className="text-sm opacity-80">Anything goes: a random moment, no theme needed.</p>
        <ul className="space-y-1 text-sm">
          <li>
            You:{' '}
            {myCount === 0
              ? 'waiting for you'
              : myCount === 1
                ? 'posted'
                : `posted ${myCount} photos`}
          </li>
          <li>
            {partner?.display_name ?? 'Partner'}: {partnerPosted ? 'posted' : 'not yet'}
          </li>
        </ul>
        {myCount >= DAILY_POST_LIMIT ? (
          <p className="text-sm">
            That's {DAILY_POST_LIMIT} photos today, the most for one day. See them in the Feed.
          </p>
        ) : (
          <>
            <input
              ref={camera}
              type="file"
              accept="image/*"
              capture="environment"
              hidden
              onChange={pick}
            />
            <input
              ref={library}
              type="file"
              accept="image/*"
              hidden
              onChange={pick}
              data-testid="library-input"
            />
            <div className="grid gap-2 sm:grid-cols-2">
              <button
                className="pixel-btn w-full"
                disabled={!online}
                onClick={() => camera.current?.click()}
              >
                {!online ? "You're offline" : myCount === 0 ? 'Take photo' : 'Add another photo'}
              </button>
              <button
                className="pixel-btn w-full"
                disabled={!online}
                onClick={() => library.current?.click()}
              >
                Choose from library
              </button>
            </div>
            <p className="text-xs opacity-80">
              {myCount === 0
                ? '+10 coins for your photo, +20 more when you both post.'
                : `You've posted today (${myCount} of ${DAILY_POST_LIMIT}). Extra photos don't earn coins.`}
            </p>
          </>
        )}
      </section>

      {file && (
        <Composer
          key={`${file.name}-${file.size}-${file.lastModified}`}
          file={file}
          online={online}
          onSubmit={submit}
          onClose={() => setFile(null)}
          onRetake={() => camera.current?.click()}
          onChooseAnother={() => library.current?.click()}
        />
      )}
      {burst !== null && (
        <p
          className="reward-burst pixel-panel fixed left-1/2 top-1/3 z-[60] px-4 py-2 font-pixel text-2xl"
          role="status"
        >
          +{burst} 🪙
        </p>
      )}
    </div>
  );
}
