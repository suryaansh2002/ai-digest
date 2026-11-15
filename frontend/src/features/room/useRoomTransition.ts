import { useEffect, type RefObject } from 'react';
import { useAreas } from '../../data/areas';
import { reducedMotion, useSettings } from '../../lib/settings';

/** Selection/input cleanup is synchronous; this only brightens the new room afterward. */
export function useRoomTransition(
  host: RefObject<HTMLElement | null>,
  active: boolean,
  ready: boolean,
) {
  useEffect(() => {
    const element = host.current;
    if (!element || !active || !ready) return;
    let animation: Animation | null = null;
    const cancel = () => {
      const previous = animation;
      animation = null;
      previous?.cancel();
    };
    const offArea = useAreas.subscribe((next, previous) => {
      if (
        next.scopeId !== previous.scopeId ||
        next.houseId !== previous.houseId ||
        next.userId !== previous.userId
      ) {
        cancel();
        return;
      }
      if (next.activeAreaId === previous.activeAreaId) {
        if (next.viewEpoch !== previous.viewEpoch) cancel();
        return;
      }
      cancel();
      if (
        !next.activeAreaId ||
        reducedMotion() ||
        document.visibilityState === 'hidden' ||
        typeof element.animate !== 'function'
      )
        return;
      const current = element.animate([{ opacity: 0.55 }, { opacity: 1 }], {
        duration: 160,
        easing: 'ease-out',
      });
      animation = current;
      current.onfinish = current.oncancel = () => {
        if (animation === current) animation = null;
      };
    });
    const offSettings = useSettings.subscribe(() => {
      if (reducedMotion()) cancel();
    });
    const media =
      typeof matchMedia === 'undefined' ? null : matchMedia('(prefers-reduced-motion: reduce)');
    const onMotion = () => {
      if (reducedMotion()) cancel();
    };
    const onHidden = () => {
      if (document.visibilityState === 'hidden') cancel();
    };
    media?.addEventListener?.('change', onMotion);
    document.addEventListener('visibilitychange', onHidden);
    return () => {
      offArea();
      offSettings();
      media?.removeEventListener?.('change', onMotion);
      document.removeEventListener('visibilitychange', onHidden);
      cancel();
    };
  }, [host, active, ready]);
}
