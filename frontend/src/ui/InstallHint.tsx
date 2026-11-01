import { useState } from 'react';

function isStandalone() {
  return (
    window.matchMedia('(display-mode: standalone)').matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}
const isIosSafari = /iphone|ipad|ipod/i.test(navigator.userAgent);

/** Shown only to iOS Safari users who haven't installed the app yet. */
export function InstallHint() {
  const [dismissed, setDismissed] = useState(false);
  if (dismissed || !isIosSafari || isStandalone()) return null;
  return (
    <div
      className="pixel-panel fixed inset-x-4 z-40 p-3 text-sm"
      style={{ bottom: 'calc(env(safe-area-inset-bottom) + 72px)' }}
    >
      <p className="font-pixel text-base">Install Pocket Home</p>
      <p>Tap Share, then Add to Home Screen.</p>
      <button className="pixel-btn mt-2" onClick={() => setDismissed(true)}>
        Got it
      </button>
    </div>
  );
}
