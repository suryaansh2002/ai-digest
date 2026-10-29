import { useEffect } from 'react';
import { useSignedUrls } from '../../data/quests';

/** Full-screen photo. Tap anywhere or press Escape to close. */
export function PhotoViewer({ path, caption, onClose }: { path: string; caption: string | null; onClose: () => void }) {
  const url = useSignedUrls([path])[path];
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-dusk/95 p-4" role="dialog" aria-modal="true" aria-label="Photo">
      <button className="pixel-btn absolute right-4" style={{ top: 'calc(env(safe-area-inset-top) + 12px)' }} onClick={onClose}>Close</button>
      {url ? <img src={url} alt={caption ?? 'Quest photo'} className="max-h-[80%] max-w-full object-contain" onClick={onClose} /> : <p className="font-pixel">Loading...</p>}
      {caption && <p className="mt-3 max-w-md text-center text-sm">{caption}</p>}
    </div>
  );
}
