import { useState } from 'react';
import { EMOJIS, toggleReaction, useQuests, type QuestPost } from '../../data/quests';
import { useSession } from '../../data/session';
import { useOnline } from '../../lib/online';
import { playSound } from '../../lib/sound';
import { inkFor } from '../../lib/colour';
import { PhotoViewer } from './PhotoViewer';

export function PostCard({ post, thumbUrl }: { post: QuestPost; thumbUrl?: string }) {
  const { profile, members } = useSession();
  const reactions = useQuests((s) => s.reactions).filter((r) => r.post_id === post.id);
  const [open, setOpen] = useState(false);
  const [failedUrl, setFailedUrl] = useState<string>();
  const broken = Boolean(thumbUrl && failedUrl === thumbUrl);
  const online = useOnline((s) => s.online);
  const author = members.find((m) => m.id === post.user_id);
  const isMine = post.user_id === profile?.id; // you can't react to your own post
  const mine = reactions.find((r) => r.user_id === profile?.id)?.emoji;
  const time = new Date(post.created_at).toLocaleTimeString([], {
    hour: 'numeric',
    minute: '2-digit',
  });

  return (
    <article
      className="pixel-panel overflow-hidden text-sm"
      aria-label={`${author?.display_name ?? 'Someone'}'s post`}
    >
      <button
        className="block aspect-[4/3] w-full bg-ink/10"
        onClick={() => setOpen(true)}
        aria-label="Open photo"
      >
        {thumbUrl && !broken ? (
          <img
            key={thumbUrl}
            src={thumbUrl}
            alt={post.caption ?? 'Quest photo'}
            className="h-full w-full object-cover"
            onError={() => setFailedUrl(thumbUrl)}
          />
        ) : (
          <span className="font-pixel text-sm">
            {broken || !online ? 'Photo unavailable right now' : 'Loading...'}
          </span>
        )}
      </button>
      <div className="space-y-1 p-3">
        <p className="flex items-center justify-between">
          <strong
            className="px-1.5 font-pixel"
            style={{
              background: author?.accent_color ?? 'var(--ink)',
              color: inkFor(author?.accent_color ?? '#2A2145'),
            }}
          >
            {author?.display_name ?? 'Someone'}
          </strong>
          <span className="text-xs opacity-70">{time}</span>
        </p>
        {post.caption && <p>{post.caption}</p>}
        <div className="flex gap-1 pt-1" role="group" aria-label="Reactions">
          {isMine
            ? EMOJIS.map((e) => ({ e, n: reactions.filter((r) => r.emoji === e).length }))
                .filter((x) => x.n > 0)
                .map(({ e, n }) => (
                  <span
                    key={e}
                    aria-label={`${n} ${e}`}
                    className="flex items-center gap-1 border-2 border-ink/30 bg-white px-2"
                  >
                    <span aria-hidden>{e}</span>
                    <span className="text-xs">{n}</span>
                  </span>
                ))
            : EMOJIS.map((e) => {
                const n = reactions.filter((r) => r.emoji === e).length;
                return (
                  <button
                    key={e}
                    aria-pressed={mine === e}
                    aria-label={`React ${e}`}
                    disabled={!online}
                    onClick={() => {
                      if (!profile) return;
                      playSound('pop');
                      void toggleReaction(post.id, profile.id, e);
                    }}
                    className={`flex items-center gap-1 border-2 px-2 ${mine === e ? 'border-berry bg-blush/40' : 'border-ink/30 bg-white'}`}
                  >
                    <span aria-hidden>{e}</span>
                    {n > 0 && <span className="text-xs">{n}</span>}
                  </button>
                );
              })}
        </div>
      </div>
      {open && (
        <PhotoViewer path={post.photo_path} caption={post.caption} onClose={() => setOpen(false)} />
      )}
    </article>
  );
}
