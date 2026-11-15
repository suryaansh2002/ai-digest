import { useItems, itemBusy } from '../../data/items';
import { useAreas } from '../../data/areas';
import { useSession } from '../../data/session';
import { canMutateHouse, houseScope, READ_ONLY_HINT } from '../../data/readiness';
import { objectContract, validObjectState } from '../../data/objectContract';
import { setItemObjectState } from '../../data/objectState';
import { useOnline, OFFLINE_HINT } from '../../lib/online';
import { beginInteraction } from '../../lib/interaction';
import { playPianoNote } from '../../lib/sound';
import { CATALOG_BY_KEY } from '../../game/catalog';
import { isUsableObject } from '../../game/usableObjects';
import { toast, useEdit } from '../decorate/editStore';

export const objectScope = () => `${houseScope()}:${useAreas.getState().viewEpoch}`;
export function lightObjectReason(): string | null {
  if (!useOnline.getState().online) return OFFLINE_HINT;
  if (!canMutateHouse()) return READ_ONLY_HINT;
  if (objectContract(useSession.getState().room) !== 'modern')
    return 'Refresh the app after the house update to use these objects.';
  return null;
}
function current(id: string, scope: string) {
  const item = useItems.getState().items.find((x) => x.id === id);
  return scope === objectScope() &&
    !useEdit.getState().editing &&
    document.visibilityState !== 'hidden' &&
    item?.is_placed &&
    item.area_id === useAreas.getState().activeAreaId &&
    isUsableObject(item.item_key)
    ? item
    : null;
}
export async function changeRoomObject(id: string, scope: string, media?: string) {
  const item = current(id, scope);
  if (!item) return;
  const reason = lightObjectReason();
  if (reason) {
    toast(reason);
    return;
  }
  if (itemBusy(id) || !validObjectState(item, true)) return;
  const desired = {
    is_on: media === undefined ? !item.is_on : item.is_on!,
    media_key: media ?? item.media_key!,
  };
  const sound = beginInteraction();
  const ok = await setItemObjectState(id, desired);
  if (!current(id, scope)) return;
  if (ok) {
    const latest = useItems.getState().items.find((x) => x.id === id);
    if (latest?.is_on === desired.is_on && latest.media_key === desired.media_key) {
      sound('object.switch');
      toast(
        media === undefined
          ? `${CATALOG_BY_KEY[item.item_key].name} ${desired.is_on ? 'on' : 'off'}.`
          : 'Selection saved.',
      );
    }
  } else
    toast(
      useItems.getState().saveError ??
        'The switch could not be confirmed. Refresh the house before trying again.',
    );
}
export const toggleRoomLight = (id: string, scope: string) => changeRoomObject(id, scope);
export function roomPianoNote(id: string, scope: string, note: number) {
  const item = current(id, scope);
  if (
    !item ||
    item.item_key !== 'piano' ||
    lightObjectReason() ||
    !Number.isInteger(note) ||
    note < 0 ||
    note > 2
  )
    return false;
  playPianoNote(note);
  return true;
}
