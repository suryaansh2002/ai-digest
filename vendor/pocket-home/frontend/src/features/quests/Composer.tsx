import { useEffect, useMemo, useState } from 'react';
import type { PostStage } from '../../data/quests';
import { useVisualViewport } from '../../lib/useVisualViewport';

export const CAPTION_MAX = 200;
/** Show the counter only when the limit is near, so it isn't noise. */
export const COUNTER_FROM = 160;

const STAGES: Record<PostStage, { label: string; percent: number }> = {
  preparing: { label: 'Preparing your photo...', percent: 25 },
  uploading: { label: 'Uploading...', percent: 65 },
  saving: { label: 'Saving...', percent: 90 },
};

export type ComposerProps = {
  file: File;
  online: boolean;
  /** Sends the post. Resolves to an error message, or null on success (the parent then closes the composer). */
  onSubmit: (caption: string, onProgress: (stage: PostStage) => void) => Promise<string | null>;
  onClose: () => void;
  onRetake: () => void;
  onChooseAnother: () => void;
};

/**
 * Full-screen post screen. Post lives in a bar that follows the visible area, so it stays above the
 * keyboard; the photo gets all the room that is left.
 */
export function Composer({ file, online, onSubmit, onClose, onRetake, onChooseAnother }: ComposerProps) {
  const viewport = useVisualViewport();
  const preview = useMemo(() => URL.createObjectURL(file), [file]);
  useEffect(() => () => URL.revokeObjectURL(preview), [preview]);
  const [caption, setCaption] = useState('');
  const [stage, setStage] = useState<PostStage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const busy = stage !== null;

  async function submit() {
    if (busy || !online) return;
    setError(null);
    setStage('preparing');
    const err = await onSubmit(caption, setStage);
    // On success the parent unmounts this screen; on failure we keep the photo and the caption.
    setStage(null);
    if (err) setError(err);
  }

  function requestClose() {
    if (busy) return;
    if (caption.trim()) setConfirmDiscard(true);
    else onClose();
  }

  const progress = stage ? STAGES[stage] : null;
  return (
    <div
      className="fixed inset-x-0 z-50 flex flex-col bg-dusk text-mist"
      style={{ top: viewport.offsetTop, height: viewport.height || undefined }}
      role="dialog"
      aria-modal="true"
      aria-label="Post your photo"
    >
      <header
        className="flex items-center justify-between gap-2 px-4 pb-2"
        style={{ paddingTop: 'max(env(safe-area-inset-top), 12px)' }}
      >
        <button className="pixel-btn" onClick={requestClose} disabled={busy} aria-label="Close">
          Close
        </button>
        <span className="flex gap-2">
          <button className="pixel-btn" onClick={onRetake} disabled={busy}>
            Retake
          </button>
          <button className="pixel-btn" onClick={onChooseAnother} disabled={busy}>
            Choose another
          </button>
        </span>
      </header>

      <div className="flex min-h-0 flex-1 items-center justify-center px-4">
        <img src={preview} alt="Your photo" className="max-h-full max-w-full object-contain" />
      </div>

      <div className="space-y-2 px-4 pt-3">
        {confirmDiscard ? (
          <div className="pixel-panel space-y-2 p-3 text-sm" role="alertdialog" aria-label="Discard this post?">
            <p>Discard this post? Your caption will be lost.</p>
            <div className="flex gap-2">
              <button className="pixel-btn" onClick={() => setConfirmDiscard(false)}>
                Keep editing
              </button>
              <button className="pixel-btn" onClick={onClose}>
                Discard
              </button>
            </div>
          </div>
        ) : (
          <label className="block text-sm">
            <span className="sr-only">Caption (optional)</span>
            <input
              value={caption}
              onChange={(e) => setCaption(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  void submit();
                }
              }}
              maxLength={CAPTION_MAX}
              placeholder="Say something (optional)"
              enterKeyHint="send"
              disabled={busy}
              className="w-full border-2 border-ink bg-white p-2 text-base text-ink"
            />
            {caption.length >= COUNTER_FROM && (
              <span className="mt-1 block text-right text-xs opacity-80" aria-live="polite">
                {caption.length} / {CAPTION_MAX}
              </span>
            )}
          </label>
        )}
        {error && (
          <p className="text-sm text-blush" role="alert">
            {error}
          </p>
        )}
      </div>

      <footer
        className="space-y-2 px-4 pt-3"
        style={{ paddingBottom: 'max(env(safe-area-inset-bottom), 12px)' }}
      >
        {progress && (
          <div className="space-y-1" aria-live="polite">
            <div
              className="h-3 w-full border-2 border-ink bg-white"
              role="progressbar"
              aria-label="Posting"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={progress.percent}
            >
              <div className="h-full bg-berry" style={{ width: `${progress.percent}%` }} />
            </div>
            <p className="text-xs">{progress.label}</p>
          </div>
        )}
        <button className="pixel-btn w-full" disabled={busy || !online} onClick={() => void submit()}>
          {busy ? 'Posting...' : !online ? "You're offline" : 'Post'}
        </button>
      </footer>
    </div>
  );
}
