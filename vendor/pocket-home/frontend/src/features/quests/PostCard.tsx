import { useHouseWritable } from '../../data/readiness';
import { useState } from 'react';
import { EMOJIS, toggleReaction, useQuests, type QuestPost } from '../../data/quests';
import { useSession } from '../../data/session';
import { playInteractionSound } from '../../lib/sound';
import { inkFor } from '../../lib/colour';

/**
 * `imageUrl` is the sharp picture (the phone-feed image, or the full photo for older posts) and `thumbUrl`
 * the small placeholder that shows blurred behind it until it has loaded. With only `thumbUrl`, that one is
 * shown as the picture.
 */
export function PostCard({
  post,
  imageUrl,
  thumbUrl,
  onOpen,
}: {
  post: QuestPost;
  imageUrl?: string;
  thumbUrl?: string;
  onOpen: () => void;
}) {
  const { profile, members } = useSession();
  const reactions = useQuests((s) => s.reactions).filter((r) => r.post_id === post.id);
  const [trayOpen, setTrayOpen] = useState(false);
  const src = imageUrl ?? thumbUrl;
  const placeholder = imageUrl && thumbUrl && thumbUrl !== imageUrl ? thumbUrl : undefined;
  const [failedUrl, setFailedUrl] = useState<string>();
  const [loadedUrl, setLoadedUrl] = useState<string>();
  const broken = Boolean(src && failedUrl === src);
  const online = useHouseWritable();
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
        className="relative block aspect-[4/3] w-full overflow-hidden bg-ink/10"
        onClick={onOpen}
        aria-label="Open photo"
      >
        {placeholder && loadedUrl !== src && (
          <img
            src={placeholder}
            alt=""
            aria-hidden
            className="absolute inset-0 h-full w-full scale-105 object-cover blur-md"
          />
        )}
        {src && !broken ? (
          <img
            key={src}
            src={src}
            alt={post.caption ?? 'Quest photo'}
            loading="lazy"
            decoding="async"
            className="absolute inset-0 h-full w-full object-cover"
            onLoad={() => setLoadedUrl(src)}
            onError={() => setFailedUrl(src)}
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
        <div className="flex flex-wrap items-center gap-1 pt-1" role="group" aria-label="Reactions">
          {isMine || !trayOpen
            ? EMOJIS.map((e) => ({ e, n: reactions.filter((r) => r.emoji === e).length }))
                .filter((x) => x.n > 0)
                .map(({ e, n }) => (
                  <span
                    key={e}
                    aria-label={`${n} ${e}`}
                    className={`flex items-center gap-1 border-2 px-2 ${!isMine && mine === e ? 'border-berry bg-blush/40' : 'border-ink/30 bg-white'}`}
                  >
                    <span aria-hidden>{e}</span>
                    <span className="text-xs">{n}</span>
                  </span>
                ))
            : null}
          {!isMine && !trayOpen && (
            <button
              aria-label="React"
              aria-expanded={false}
              disabled={!online}
              onClick={() => setTrayOpen(true)}
              className="flex min-h-9 items-center gap-1 border-2 border-ink/30 bg-white px-2"
            >
              <span aria-hidden>{mine ?? '☺'}</span>
              <span className="text-xs">{mine ? 'Change' : 'React'}</span>
            </button>
          )}
          {!isMine &&
            trayOpen &&
            EMOJIS.map((e) => {
              const n = reactions.filter((r) => r.emoji === e).length;
              return (
                <button
                  key={e}
                  aria-pressed={mine === e}
                  aria-label={`React ${e}`}
                  disabled={!online}
                  onClick={() => {
                    if (!profile) return;
                    playInteractionSound('photo.react');
                    void toggleReaction(post.id, profile.id, e);
                    setTrayOpen(false);
                  }}
                  className={`flex min-h-9 items-center gap-1 border-2 px-2 ${mine === e ? 'border-berry bg-blush/40' : 'border-ink/30 bg-white'}`}
                >
                  <span aria-hidden>{e}</span>
                  {n > 0 && <span className="text-xs">{n}</span>}
                </button>
              );
            })}
        </div>
      </div>
    </article>
  );
}
