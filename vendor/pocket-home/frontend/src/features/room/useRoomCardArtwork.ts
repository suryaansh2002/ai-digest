import { useEffect, useRef, useState } from 'react';

/** One observer per open list; offscreen cards keep text/actions but allocate no art. */
export function useRoomCardArtwork(open: boolean, scope: string) {
  const list = useRef<HTMLUListElement>(null);
  const [visible, setVisible] = useState<{ scope: string; ids: Set<string> }>({
    scope: '',
    ids: new Set(),
  });
  useEffect(() => {
    if (!open || !list.current || typeof IntersectionObserver === 'undefined') return;
    let stopped = false;
    const observer = new IntersectionObserver(
      (entries) => {
        if (stopped) return;
        setVisible((previous) => {
          const next = new Set(previous.scope === scope ? previous.ids : []);
          for (const entry of entries) {
            const id = (entry.target as HTMLElement).dataset.roomCard!;
            if (entry.isIntersecting) next.add(id);
            else next.delete(id);
          }
          return { scope, ids: next };
        });
      },
      { rootMargin: '80px' },
    );
    for (const element of list.current.querySelectorAll('[data-room-card]'))
      observer.observe(element);
    return () => {
      stopped = true;
      observer.disconnect();
    };
  }, [open, scope]);
  return {
    list,
    showArtwork: (id: string) =>
      typeof IntersectionObserver === 'undefined' ||
      (visible.scope === scope && visible.ids.has(id)),
  };
}
