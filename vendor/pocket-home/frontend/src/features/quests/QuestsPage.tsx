import { useEffect, useMemo, useRef, useState } from 'react';
import { postQuest, useQuests } from '../../data/quests';
import { useSession } from '../../data/session';
import { dateInTz } from '../../lib/date';
import { DAILY_POST_LIMIT, displayStreak } from '../../lib/streak';
import { BottomSheet } from '../../ui/BottomSheet';
import { toast } from '../decorate/editStore';
import { useOnline } from '../../lib/online';
import { playSound } from '../../lib/sound';

export function QuestsPage() {
  const { room, profile, members } = useSession();
  const posts = useQuests((s) => s.posts);
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [caption, setCaption] = useState('');
  const [busy, setBusy] = useState(false);
  const online = useOnline((s) => s.online);
  const [error, setError] = useState<string | null>(null);

  const today = dateInTz(room?.timezone ?? 'UTC');
  const myCount = posts.filter((p) => p.user_id === profile?.id && p.quest_date === today).length;
  const partner = members.find((m) => m.id !== profile?.id);
  const partnerPosted = posts.some((p) => p.user_id === partner?.id && p.quest_date === today);
  const streak = room ? displayStreak(room.streak_count, room.last_streak_date, today) : 0;
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
  useEffect(
    () => () => {
      if (preview) URL.revokeObjectURL(preview);
    },
    [preview],
  );

  if (!room || !profile) return null;

  async function submit() {
    if (!file || !room || !profile) return;
    setBusy(true);
    setError(null);
    const err = await postQuest({
      file,
      caption,
      roomId: room.id,
      userId: profile.id,
      date: today,
    });
    setBusy(false);
    if (err) {
      playSound('error');
      setError(err);
      return;
    }
    playSound('post');
    setFile(null);
    setCaption('');
    toast(
      myCount > 0
        ? "Added! Extra photos don't earn coins."
        : partnerPosted
          ? 'Posted! +30 coins, and your streak grows.'
          : 'Posted! +10 coins. +20 more when they post too.',
    );
  }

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
              ref={input}
              type="file"
              accept="image/*"
              capture="environment"
              hidden
              onChange={(e) => {
                setFile(e.target.files?.[0] ?? null);
                setError(null);
                e.target.value = '';
              }}
            />
            <button
              className="pixel-btn w-full"
              disabled={!online}
              onClick={() => input.current?.click()}
            >
              {!online ? "You're offline" : myCount === 0 ? 'Take photo' : 'Add another photo'}
            </button>
            <p className="text-xs opacity-80">
              {myCount === 0
                ? '+10 coins for your photo, +20 more when you both post.'
                : `You've posted today (${myCount} of ${DAILY_POST_LIMIT}). Extra photos don't earn coins.`}
            </p>
          </>
        )}
      </section>

      <BottomSheet
        open={Boolean(file)}
        title="Post your photo"
        onClose={() => !busy && setFile(null)}
      >
        {preview && (
          <img src={preview} alt="Your photo" className="mb-3 max-h-64 w-full object-contain" />
        )}
        <label className="block text-sm">
          Caption (optional)
          <input
            value={caption}
            onChange={(e) => setCaption(e.target.value)}
            maxLength={200}
            className="w-full border-2 border-ink bg-white p-2 text-ink"
          />
        </label>
        {error && (
          <p className="mt-2 text-sm text-berry-strong" role="alert">
            {error}
          </p>
        )}
        <button
          className="pixel-btn mt-3 w-full"
          disabled={busy || !online}
          onClick={() => void submit()}
        >
          {busy ? 'Posting...' : 'Post'}
        </button>
      </BottomSheet>
    </div>
  );
}
