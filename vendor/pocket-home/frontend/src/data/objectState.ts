import { OBJECT_DEFINITIONS, validObjectMedia } from '../game/objectDefinitions';
import { useAreas } from './areas';
import { applyItemChange, explainError, fetchItems, itemBusy, useItems, type Item } from './items';
import { objectContract, validObjectState } from './objectContract';
import { validItemPose } from './furnitureContract';
import { canMutateHouse, houseScope } from './readiness';
import { useSession } from './session';
import { supabase } from './supabase';

/** Explicit desired state; no optimistic sound/state or automatic mutation retry. */
export async function setItemObjectState(
  id: string,
  desired: { is_on: boolean; media_key: string | null },
): Promise<boolean> {
  const before = useItems.getState().items.find((item) => item.id === id);
  const area = useAreas.getState(),
    session = useSession.getState();
  if (
    !before ||
    !canMutateHouse(before.room_id) ||
    itemBusy(id) ||
    objectContract(session.room) !== 'modern' ||
    !validObjectState(before, true) ||
    !validItemPose(before, true) ||
    !before.is_placed ||
    before.area_id !== area.activeAreaId ||
    OBJECT_DEFINITIONS[before.item_key]?.action !== 'toggle' ||
    typeof desired.is_on !== 'boolean' ||
    !validObjectMedia(before.item_key, desired.media_key)
  )
    return false;
  const scope = houseScope(),
    epoch = area.viewEpoch,
    active = area.activeAreaId;
  const token = `${scope}:${crypto.randomUUID()}`;
  const current = () =>
    houseScope() === scope &&
    useAreas.getState().viewEpoch === epoch &&
    useAreas.getState().activeAreaId === active &&
    !useSession.getState().fromSnapshot;
  useItems.setState((s) => ({ pending: { ...s.pending, [id]: token }, saveError: null }));
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const { data, error } = await supabase
      .rpc('set_item_state', {
        p_room: before.room_id,
        p_item: id,
        p_is_on: desired.is_on,
        p_media_key: desired.media_key,
        p_expected_state_version: before.state_version,
        p_expected_placement_version: before.placement_version,
      })
      .abortSignal(controller.signal);
    if (!current()) {
      if (houseScope() === scope) {
        useItems.setState((s) => ({ unconfirmed: { ...s.unconfirmed, [id]: token } }));
        await fetchItems(before.room_id);
      }
      return false;
    }
    if (error) throw error;
    const row = data as Item;
    if (
      !row ||
      row.id !== id ||
      row.room_id !== before.room_id ||
      row.item_key !== before.item_key ||
      !validItemPose(row, true) ||
      !validObjectState(row, true) ||
      row.is_on !== desired.is_on ||
      row.media_key !== desired.media_key ||
      row.state_version !==
        before.state_version! +
          (before.is_on !== desired.is_on || before.media_key !== desired.media_key ? 1 : 0) ||
      row.placement_version !== before.placement_version
    )
      throw new Error('Invalid object response');
    if (!useItems.getState().items.some((item) => item.id === id)) {
      await fetchItems(before.room_id);
      return false; // Partner sold it; do not resurrect it.
    }
    applyItemChange('UPDATE', row);
    return true;
  } catch (error) {
    if (houseScope() === scope) {
      useItems.setState((s) => ({
        unconfirmed: { ...s.unconfirmed, [id]: token },
        saveError: current()
          ? explainError(
              error instanceof Error
                ? error.message
                : ((error as { message?: string })?.message ?? ''),
            )
          : s.saveError,
      }));
      await fetchItems(before.room_id); // Reconcile once; never resend the write.
    }
    return false;
  } finally {
    clearTimeout(timer);
    if (useItems.getState().pending[id] === token)
      useItems.setState((s) => {
        const pending = { ...s.pending };
        delete pending[id];
        return { pending };
      });
  }
}
