import { useEffect } from 'react';
import { useSession } from '../data/session';
import { useAreas } from '../data/areas';
import { resetAudioScope } from '../lib/sound';

/** Data scope changes invalidate in-flight action tokens before their callbacks return. */
export function useAudioLifecycle(scene: string) {
  useEffect(() => {
    const session = useSession.subscribe((next, old) => {
      if (next.profile?.id !== old.profile?.id || next.room?.id !== old.room?.id) resetAudioScope();
    });
    const areas = useAreas.subscribe((next, old) => {
      if (next.activeAreaId !== old.activeAreaId || next.viewEpoch !== old.viewEpoch)
        resetAudioScope();
    });
    return () => {
      session();
      areas();
      resetAudioScope();
    };
  }, []);
  useEffect(() => () => resetAudioScope(), [scene]);
}
