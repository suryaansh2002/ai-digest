import { useCallback, useEffect, useState } from 'react';
import { useItems } from '../../data/items';
import { useAreas } from '../../data/areas';
import { useSession } from '../../data/session';
import { useOnline } from '../../lib/online';
import { areaItems } from '../../game/areaItems';
import { isUsableObject } from '../../game/usableObjects';
import { bus } from '../../game/bus';
import { useEdit } from '../decorate/editStore';
import { useFurnitureUi } from './furnitureUi';
import { RoomActionSheet } from './RoomActionSheet';
import { ObjectControls } from './ObjectControls';
import { changeRoomObject, lightObjectReason, roomPianoNote } from './objectActions';
import { attachObjectListening } from './objectListening';
export { toggleRoomLight, lightObjectReason } from './objectActions';

export function useObjectActions() {
  const state = useItems(),
    areas = useAreas(),
    session = useSession(),
    editing = useEdit((s) => s.editing);
  useOnline();
  const activity = useFurnitureUi((s) => s.activity);
  const scope = `${session.profile?.id}:${session.room?.id}:${areas.scopeId}:${areas.viewEpoch}`;
  const [openScope, setOpenScope] = useState<string | null>(null);
  if (openScope && (openScope !== scope || editing)) setOpenScope(null);
  const close = useCallback(() => setOpenScope(null), []);
  useEffect(() => {
    const offToggle = bus.on('objectToggle', ({ item, epoch }) => {
      if (epoch === useAreas.getState().viewEpoch) void changeRoomObject(item, scope);
    });
    const offNote = bus.on('objectNote', ({ item, epoch, note }) => {
      if (epoch === useAreas.getState().viewEpoch && roomPianoNote(item, scope, note))
        bus.emit('objectNoteFx', { item, epoch, note });
    });
    const offListening = attachObjectListening();
    const offOpen = bus.on('objectsOpen', ({ epoch }) => {
      if (epoch === useAreas.getState().viewEpoch && !useEdit.getState().editing)
        setOpenScope(scope);
    });
    const hide = () => {
      if (document.visibilityState === 'hidden') close();
    };
    document.addEventListener('visibilitychange', hide);
    return () => {
      offToggle();
      offNote();
      offListening();
      offOpen();
      document.removeEventListener('visibilitychange', hide);
    };
  }, [scope, close]);
  const objects = areaItems(state.items, areas.activeAreaId, areas.status === 'legacy').filter(
    (item) => isUsableObject(item.item_key),
  );
  const reason = lightObjectReason();
  const rows = <ObjectControls objects={objects} scope={scope} reason={reason} />;
  return {
    show: objects.length > 0,
    rows,
    sheet:
      openScope === scope && !editing ? (
        <RoomActionSheet title="Objects in this room" onClose={close}>
          {rows}
          {activity?.epoch === areas.viewEpoch && (
            <button
              className="pixel-quiet mt-3 min-h-11"
              onClick={() => bus.emit('furnitureLeave', { epoch: areas.viewEpoch })}
            >
              {activity.status === 'posed' ? 'Stand up' : 'Cancel'}
            </button>
          )}
        </RoomActionSheet>
      ) : null,
  };
}
