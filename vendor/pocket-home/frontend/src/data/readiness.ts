import { useSession } from './session';
import { useAreas } from './areas';
import { useOnline } from '../lib/online';

export const READ_ONLY_HINT = 'Reconnect and load your house before making changes.';
export function canMutateHouse(houseId?: string): boolean {
  const s = useSession.getState(),
    a = useAreas.getState();
  return (
    useOnline.getState().online &&
    s.status === 'ready' &&
    !s.fromSnapshot &&
    !!s.profile &&
    !!s.room &&
    (!houseId || s.room.id === houseId) &&
    a.houseId === s.room.id &&
    a.userId === s.profile.id &&
    a.status === 'ready' &&
    a.complete &&
    !!a.activeAreaId
  );
}
export function houseScope(): string {
  const s = useSession.getState(),
    a = useAreas.getState();
  return `${s.profile?.id}:${s.room?.id}:${a.scopeId}`;
}
export function useHouseWritable(): boolean {
  useSession();
  useAreas();
  useOnline();
  return canMutateHouse();
}
