import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import {
  EMOJIS,
  signedUrls,
  toggleReaction,
  useQuests,
  useSignedUrls,
  type QuestPost,
} from '../../data/quests';
import { useHouseWritable } from '../../data/readiness';
import { useSession } from '../../data/session';
import {
  BUTTON_ZOOM,
  DOUBLE_TAP_MS,
  MIN_SCALE,
  clampPan,
  dismissOpacity,
  distance,
  fittedSize,
  isDoubleTap,
  isMostlyVertical,
  isTap,
  isZoomed,
  pinchScale,
  shouldDismiss,
  type Point,
  type Tap,
} from '../../lib/gestures';
import { inkFor } from '../../lib/colour';
import { OFFLINE_HINT, useOnline } from '../../lib/online';
import { photoFileName, savePhoto } from '../../lib/savePhoto';
import { beginInteraction } from '../../lib/interaction';
import { playInteractionSound, resetAudioScope } from '../../lib/sound';
import { toast } from '../decorate/editStore';

/** How long the floating heart from a double tap stays on screen. */
export const HEART_MS = 800;

type SlideProps = {
  post: QuestPost;
  /** The photo on screen. The others are kept ready beside it but hidden from screen readers. */
  active: boolean;
  near: boolean;
  fullUrl?: string;
  feedUrl?: string;
  zoomCommand: number;
  onTap: () => void;
  onDoubleTap: () => void;
  onDismiss: () => void;
  onDrag: (dy: number) => void;
  onZoomChange: (zoomed: boolean) => void;
};

/** One photo: pinch to zoom, drag to pan when zoomed, drag down to close, tap and double tap. */
function Slide({
  post,
  active,
  near,
  fullUrl,
  feedUrl,
  zoomCommand,
  onTap,
  onDoubleTap,
  onDismiss,
  onDrag,
  onZoomChange,
}: SlideProps) {
  const box = useRef<HTMLDivElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const [scale, setScale] = useState(MIN_SCALE);
  const [offset, setOffset] = useState<Point>({ x: 0, y: 0 });
  const [dragY, setDragY] = useState(0);
  const [moving, setMoving] = useState(false);
  const pointers = useRef(new Map<number, Point>());
  const gesture = useRef({
    mode: 'none' as 'none' | 'maybe' | 'pinch' | 'pan' | 'drag' | 'scroll',
    startPoint: { x: 0, y: 0 },
    startOffset: { x: 0, y: 0 },
    startT: 0,
    startDistance: 0,
    startScale: 1,
  });
  const lastTap = useRef<Tap | null>(null);
  const tapTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const zoomed = isZoomed(scale);

  useEffect(() => () => clearTimeout(tapTimer.current), []);
  useEffect(() => {
    onZoomChange(zoomed);
  }, [zoomed, onZoomChange]);
  // The Zoom button toggles between fitted and zoomed in.
  const firstCommand = useRef(zoomCommand);
  useEffect(() => {
    if (zoomCommand === firstCommand.current) return;
    firstCommand.current = zoomCommand;
    setOffset({ x: 0, y: 0 });
    setScale((s) => (isZoomed(s) ? MIN_SCALE : BUTTON_ZOOM));
  }, [zoomCommand]);

  const limits = (nextScale: number, next: Point): Point => {
    const rect = box.current?.getBoundingClientRect();
    const size = { w: rect?.width ?? 0, h: rect?.height ?? 0 };
    const img = image.current;
    const content = fittedSize({ w: img?.naturalWidth ?? 0, h: img?.naturalHeight ?? 0 }, size);
    return clampPan(next, nextScale, size, content);
  };

  function down(e: React.PointerEvent) {
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const g = gesture.current;
    if (pointers.current.size === 2) {
      const [a, b] = [...pointers.current.values()];
      g.mode = 'pinch';
      g.startDistance = distance(a, b);
      g.startScale = scale;
      clearTimeout(tapTimer.current);
      setMoving(true);
    } else if (pointers.current.size === 1) {
      g.mode = zoomed ? 'pan' : 'maybe';
      g.startPoint = { x: e.clientX, y: e.clientY };
      g.startOffset = offset;
      g.startT = e.timeStamp;
    }
  }

  function move(e: React.PointerEvent) {
    if (!pointers.current.has(e.pointerId)) return;
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const g = gesture.current;
    if (g.mode === 'pinch' && pointers.current.size >= 2) {
      const [a, b] = [...pointers.current.values()];
      const next = pinchScale(g.startScale, g.startDistance, distance(a, b));
      setScale(next);
      setOffset((o) => limits(next, o));
      return;
    }
    const dx = e.clientX - g.startPoint.x;
    const dy = e.clientY - g.startPoint.y;
    if (g.mode === 'pan') {
      setMoving(true);
      setOffset(limits(scale, { x: g.startOffset.x + dx, y: g.startOffset.y + dy }));
    } else if (g.mode === 'maybe' && Math.hypot(dx, dy) > 10) {
      if (isMostlyVertical(dx, dy) && dy > 0) {
        g.mode = 'drag';
        setMoving(true);
        (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId);
      } else {
        g.mode = 'scroll'; // sideways: the browser's swipe between photos takes over
      }
    }
    if (g.mode === 'drag') {
      setDragY(Math.max(0, dy));
      onDrag(Math.max(0, dy));
    }
  }

  function up(e: React.PointerEvent) {
    const g = gesture.current;
    const known = pointers.current.delete(e.pointerId);
    if (!known) return;
    if (g.mode === 'pinch') {
      if (pointers.current.size < 2) {
        g.mode = 'none';
        setMoving(false);
        if (!isZoomed(scale)) {
          setScale(MIN_SCALE);
          setOffset({ x: 0, y: 0 });
        }
      }
      return;
    }
    const dx = e.clientX - g.startPoint.x;
    const dy = e.clientY - g.startPoint.y;
    const mode = g.mode;
    g.mode = 'none';
    setMoving(false);
    if (mode === 'drag') {
      if (e.type !== 'pointercancel' && shouldDismiss(dx, dy, scale)) onDismiss();
      else {
        setDragY(0);
        onDrag(0);
      }
      return;
    }
    if (
      mode === 'maybe' &&
      e.type !== 'pointercancel' &&
      isTap(Math.hypot(dx, dy), e.timeStamp - g.startT)
    ) {
      const now: Tap = { t: e.timeStamp, x: e.clientX, y: e.clientY };
      if (isDoubleTap(lastTap.current, now)) {
        clearTimeout(tapTimer.current);
        lastTap.current = null;
        onDoubleTap();
      } else {
        lastTap.current = now;
        tapTimer.current = setTimeout(() => {
          lastTap.current = null;
          onTap();
        }, DOUBLE_TAP_MS);
      }
    } else if (mode === 'pan' && isTap(Math.hypot(dx, dy), e.timeStamp - g.startT)) {
      // A tap while zoomed in: a double tap zooms back out.
      const now: Tap = { t: e.timeStamp, x: e.clientX, y: e.clientY };
      if (isDoubleTap(lastTap.current, now)) {
        lastTap.current = null;
        setScale(MIN_SCALE);
        setOffset({ x: 0, y: 0 });
      } else lastTap.current = now;
    }
  }

  return (
    <div
      role="group"
      aria-roledescription="slide"
      aria-label={post.caption ?? 'Photo'}
      aria-hidden={active ? undefined : true}
      className="flex h-full w-full shrink-0 snap-center items-center justify-center overflow-hidden"
      style={{ touchAction: zoomed ? 'none' : 'pan-x' }}
      onPointerDown={down}
      onPointerMove={move}
      onPointerUp={up}
      onPointerCancel={up}
    >
      {near && (
        <div
          ref={box}
          className="relative flex h-full w-full items-center justify-center"
          style={{
            transform: `translate(${offset.x}px, ${offset.y + dragY}px) scale(${scale})`,
            transition: moving ? 'none' : 'transform 0.2s ease-out',
          }}
        >
          {/* The feed image is usually already loaded: it shows at once while the full photo arrives. */}
          {feedUrl && feedUrl !== fullUrl && (
            <img
              src={feedUrl}
              alt=""
              aria-hidden
              className="absolute max-h-full max-w-full object-contain"
              draggable={false}
            />
          )}
          {fullUrl ? (
            <img
              ref={image}
              src={fullUrl}
              alt={post.caption ?? 'Photo'}
              className="relative max-h-full max-w-full select-none object-contain"
              draggable={false}
              decoding="async"
            />
          ) : (
            !feedUrl && <p className="font-pixel text-mist">Loading...</p>
          )}
        </div>
      )}
    </div>
  );
}

/**
 * Full-screen gallery over the Feed: swipe between photos, pinch or use Zoom, drag down to close, tap to
 * hide the controls, double tap to send a heart, and react from a bar where the thumb is.
 */
export function PhotoGallery({
  posts,
  startId,
  onClose,
}: {
  posts: QuestPost[];
  startId: string;
  onClose: () => void;
}) {
  const { profile, members } = useSession();
  const reactions = useQuests((s) => s.reactions);
  const online = useHouseWritable();
  const connected = useOnline((s) => s.online);
  const [saving, setSaving] = useState(false);
  const track = useRef<HTMLDivElement>(null);
  const dialog = useRef<HTMLDivElement>(null);
  const [currentId, setCurrentId] = useState(startId);
  const [chrome, setChrome] = useState(true);
  const [zoomed, setZoomed] = useState(false);
  const [zoomCommand, setZoomCommand] = useState(0);
  const [backdrop, setBackdrop] = useState(1);
  const [hearts, setHearts] = useState<number[]>([]);

  const found = posts.findIndex((p) => p.id === currentId);
  const index = found >= 0 ? found : 0;
  const post = posts[index];
  useEffect(() => () => resetAudioScope(), [post?.id]);

  // Sign the photos around the one on screen (the full photo and the feed image the Feed already has).
  const nearby = [index - 1, index, index + 1].flatMap((i) => (posts[i] ? [posts[i]] : []));
  const urls = useSignedUrls(nearby.flatMap((p) => [p.photo_path, p.feed_path ?? p.photo_path]));

  // Preload the neighbours' full photos so the next swipe is already sharp.
  useEffect(() => {
    for (const p of [posts[index - 1], posts[index + 1]]) {
      const url = p ? urls[p.photo_path] : undefined;
      if (url) new Image().src = url;
    }
  }, [index, posts, urls]);

  // Lock the page behind, and give focus to the gallery (handing it back when it closes).
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    dialog.current?.focus();
    return () => {
      document.body.style.overflow = previous;
      opener?.focus?.();
    };
  }, []);

  const scrollToIndex = (i: number, smooth: boolean) => {
    const el = track.current;
    if (!el || el.clientWidth === 0) return;
    el.scrollTo({ left: i * el.clientWidth, behavior: smooth ? 'smooth' : 'auto' });
  };
  // Start on the tapped photo, and keep the same photo in view if the list changes under us.
  useLayoutEffect(() => {
    const el = track.current;
    if (el && el.clientWidth > 0 && Math.round(el.scrollLeft / el.clientWidth) !== index)
      scrollToIndex(index, false);
  }, [index]);

  function onScroll() {
    const el = track.current;
    if (!el || el.clientWidth === 0) return;
    const i = Math.round(el.scrollLeft / el.clientWidth);
    const next = posts[i];
    if (next && next.id !== currentId) {
      setCurrentId(next.id);
      setBackdrop(1);
    }
  }

  const go = (delta: number) => {
    const target = posts[index + delta];
    if (!target) return;
    setCurrentId(target.id);
    // A jump, not a smooth scroll: scroll events fired mid-animation still report the old photo and would
    // pull the view back. Swiping, which the browser animates itself, is unaffected.
    scrollToIndex(index + delta, false);
  };

  // Keys are heard on the whole window while the gallery is open: after a tap or a double tap on the photo
  // the focus is no longer inside the dialog, and Escape and the arrows must keep working.
  const handleKey = (e: KeyboardEvent) => {
    if (e.key === 'Escape') onClose();
    else if (e.key === 'ArrowLeft') go(-1);
    else if (e.key === 'ArrowRight') go(1);
    else if (e.key === 'Tab') {
      const focusable = [
        ...(dialog.current?.querySelectorAll<HTMLElement>('button:not([disabled])') ?? []),
      ];
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const outside = !dialog.current?.contains(document.activeElement);
      if (outside || (e.shiftKey && document.activeElement === first)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
  };
  const latestKey = useRef(handleKey);
  useEffect(() => {
    latestKey.current = handleKey;
  });
  useEffect(() => {
    const listener = (e: KeyboardEvent) => latestKey.current(e);
    window.addEventListener('keydown', listener);
    return () => window.removeEventListener('keydown', listener);
  }, []);

  if (!post || !profile) return null;
  const author = members.find((m) => m.id === post.user_id);
  const isMine = post.user_id === profile.id;

  /** Saves the full-size photo on screen: the share sheet on phones, a download elsewhere. */
  async function save() {
    if (saving || !connected) return;
    const sound = beginInteraction();
    setSaving(true);
    const url = (await signedUrls([post.photo_path]))[post.photo_path];
    const outcome = url
      ? await savePhoto(url, photoFileName(post.quest_date, author?.display_name ?? ''))
      : 'failed';
    setSaving(false);
    if (outcome === 'failed') {
      sound('action.reject');
      toast("Couldn't save that photo. Try again in a moment.");
    } else if (outcome === 'downloaded') {
      sound('photo.save');
      toast('Photo saved');
    }
  }
  const forPost = reactions.filter((r) => r.post_id === post.id);
  const mine = forPost.find((r) => r.user_id === profile.id)?.emoji;
  const time = new Date(post.created_at).toLocaleTimeString([], {
    hour: 'numeric',
    minute: '2-digit',
  });

  function react(emoji: string) {
    if (!online || isMine) return;
    playInteractionSound('photo.react');
    void toggleReaction(post.id, profile!.id, emoji);
  }
  // Double tap: a quick heart. It sets the heart if you haven't, and never removes one you gave.
  function heart() {
    if (isMine) return;
    setHearts((h) => [...h, Date.now()]);
    setTimeout(() => setHearts((h) => h.slice(1)), HEART_MS);
    if (online && mine !== '❤️') {
      playInteractionSound('photo.react');
      void toggleReaction(post.id, profile!.id, '❤️');
    }
  }

  const bar = 'transition-opacity duration-200';
  return (
    <div
      ref={dialog}
      className="fixed inset-0 z-50 flex flex-col overscroll-contain text-mist outline-none"
      role="dialog"
      aria-modal="true"
      aria-label="Photo"
      aria-roledescription="carousel"
      tabIndex={-1}
    >
      <div className="absolute inset-0 bg-dusk" style={{ opacity: backdrop * 0.97 }} aria-hidden />

      <header
        className={`relative z-10 flex items-center justify-between px-4 pb-2 ${bar} ${chrome ? 'opacity-100' : 'pointer-events-none opacity-0'}`}
        style={{ paddingTop: 'max(env(safe-area-inset-top), 12px)' }}
      >
        <span className="font-pixel text-lg" aria-live="polite">
          {index + 1} / {posts.length}
        </span>
        <span className="flex gap-2">
          <button
            className="pixel-btn min-h-11"
            disabled={saving || !connected}
            title={connected ? undefined : OFFLINE_HINT}
            onClick={() => void save()}
            aria-label="Save photo"
          >
            {saving ? 'Saving...' : 'Save'}
          </button>
          <button
            className="pixel-btn"
            onClick={() => setZoomCommand((c) => c + 1)}
            aria-label={zoomed ? 'Zoom out' : 'Zoom in'}
          >
            {zoomed ? 'Zoom out' : 'Zoom'}
          </button>
          <button className="pixel-btn min-h-11 min-w-11" onClick={onClose} aria-label="Close">
            Close
          </button>
        </span>
      </header>

      <div className="relative z-10 min-h-0 flex-1">
        <div
          ref={track}
          className="flex h-full snap-x snap-mandatory overflow-y-hidden"
          style={{
            overflowX: zoomed ? 'hidden' : 'auto',
            scrollbarWidth: 'none',
            overscrollBehavior: 'contain',
          }}
          onScroll={onScroll}
        >
          {posts.map((p, i) => (
            <Slide
              key={p.id}
              post={p}
              active={i === index}
              near={Math.abs(i - index) <= 1}
              fullUrl={urls[p.photo_path]}
              feedUrl={urls[p.feed_path ?? p.photo_path]}
              zoomCommand={i === index ? zoomCommand : 0}
              onTap={() => setChrome((c) => !c)}
              onDoubleTap={heart}
              onDismiss={onClose}
              onDrag={(dy) => setBackdrop(dismissOpacity(dy))}
              onZoomChange={(z) => i === index && setZoomed(z)}
            />
          ))}
        </div>
        {index > 0 && (
          <button
            className={`pixel-btn absolute left-2 top-1/2 z-20 hidden -translate-y-1/2 sm:block ${chrome ? '' : 'sm:hidden'}`}
            onClick={() => go(-1)}
            aria-label="Previous photo"
          >
            ‹
          </button>
        )}
        {index < posts.length - 1 && (
          <button
            className={`pixel-btn absolute right-2 top-1/2 z-20 hidden -translate-y-1/2 sm:block ${chrome ? '' : 'sm:hidden'}`}
            onClick={() => go(1)}
            aria-label="Next photo"
          >
            ›
          </button>
        )}
        {hearts.map((id) => (
          <span
            key={id}
            className="heart-pop pointer-events-none absolute left-1/2 top-1/2 z-20 text-6xl"
            aria-hidden
          >
            ❤️
          </span>
        ))}
      </div>

      <footer
        className={`relative z-10 space-y-2 px-4 pt-2 ${bar} ${chrome ? 'opacity-100' : 'pointer-events-none opacity-0'}`}
        style={{ paddingBottom: 'max(env(safe-area-inset-bottom), 12px)' }}
      >
        <p className="flex items-center gap-2 text-sm">
          <strong
            className="px-1.5 font-pixel"
            style={{
              background: author?.accent_color ?? 'var(--ink)',
              color: inkFor(author?.accent_color ?? '#2A2145'),
            }}
          >
            {author?.display_name ?? 'Someone'}
          </strong>
          <span className="text-xs opacity-80">{time}</span>
        </p>
        {post.caption && <p className="text-sm">{post.caption}</p>}
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Reactions">
          {EMOJIS.map((e) => {
            const people = forPost.filter((r) => r.emoji === e);
            const who = people.map((r) =>
              r.user_id === profile.id
                ? 'You'
                : (members.find((m) => m.id === r.user_id)?.display_name ?? 'Someone'),
            );
            if (isMine) {
              return people.length ? (
                <span
                  key={e}
                  className="flex min-h-11 items-center gap-1 border-2 border-mist/40 px-3"
                  aria-label={`${people.length} ${e}: ${who.join(', ')}`}
                >
                  <span aria-hidden>{e}</span>
                  <span className="text-sm">{people.length}</span>
                </span>
              ) : null;
            }
            return (
              <button
                key={e}
                aria-pressed={mine === e}
                aria-label={`React ${e}`}
                disabled={!online}
                onClick={() => react(e)}
                className={`flex min-h-11 min-w-11 items-center justify-center gap-1 border-2 px-3 text-xl ${mine === e ? 'border-berry bg-blush/40' : 'border-mist/40'}`}
              >
                <span aria-hidden>{e}</span>
                {people.length > 0 && <span className="text-sm">{people.length}</span>}
              </button>
            );
          })}
          {isMine && forPost.length === 0 && (
            <span className="text-xs opacity-70">No reactions yet</span>
          )}
        </div>
      </footer>
    </div>
  );
}
