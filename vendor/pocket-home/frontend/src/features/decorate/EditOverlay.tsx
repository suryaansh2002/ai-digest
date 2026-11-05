import { useHouseWritable } from '../../data/readiness';
import { itemBusy, updateItem, useItems } from '../../data/items';
import { useSession } from '../../data/session';
import { nextItemRotation, supportedRotations } from '../../game/itemPose';
import { checkPlacement } from '../../game/placementGuard';
import { CATALOG_BY_KEY } from '../../game/catalog';
import { useOnline } from '../../lib/online';
import { captureAudioScope, playInteractionSound } from '../../lib/sound';
import type { InteractionCue } from '../../lib/soundPalette';
import { cancelPlacing, stopEditing, toast, useEdit } from './editStore';
import { InventorySheet } from './InventorySheet';

/** Edit-mode controls drawn over the room canvas. */
export function EditOverlay() {
  const { editing, selectedId, placingId, ghost, draft } = useEdit();
  const { items, error, saveError } = useItems();
  const rotationEnabled = useSession((s) => s.room?.furniture_rotation_enabled === true);
  const online = useHouseWritable();
  const selected = items.find((i) => i.id === selectedId);
  const placing = items.find((i) => i.id === placingId);
  const focus = placing ?? selected;
  const focusName = focus ? (CATALOG_BY_KEY[focus.item_key]?.name ?? focus.item_key) : null;
  const busy = !!focus && itemBusy(focus.id);
  const canRotate =
    rotationEnabled && !!focus && supportedRotations(CATALOG_BY_KEY[focus.item_key]).length > 1;

  async function save(
    id: string,
    patch: Parameters<typeof updateItem>[1],
    cue: InteractionCue,
    version?: number,
  ) {
    const scope = captureAudioScope();
    const operationId = crypto.randomUUID();
    const ok = await updateItem(id, patch, version);
    playInteractionSound(ok ? cue : 'action.reject', { scope, operationId });
    if (!ok && scope === captureAudioScope())
      toast(
        useItems.getState().saveError ??
          useItems.getState().error ??
          "Couldn't save that. Try again.",
      );
    return ok && scope === captureAudioScope();
  }

  async function place() {
    if (!useOnline.getState().online || !placingId || !ghost?.ok) return;
    const ok = await save(
      placingId,
      {
        is_placed: true,
        tile_x: ghost.x,
        tile_y: ghost.y,
        ...(draft ? { rotation: draft.rotation, flipped: draft.flipped } : {}),
      },
      'edit.place',
      draft?.version,
    );
    if (ok) cancelPlacing();
  }
  async function flip() {
    if (!useOnline.getState().online) return;
    if (placing && draft) {
      useEdit.setState({ draft: { ...draft, flipped: !draft.flipped } });
      playInteractionSound('edit.preview');
    } else if (selected)
      await save(
        selected.id,
        { flipped: !selected.flipped },
        'edit.flip',
        selected.placement_version,
      );
  }
  async function rotate() {
    if (!online || !focus || busy || !canRotate) return;
    const rotation = nextItemRotation(
      CATALOG_BY_KEY[focus.item_key],
      draft?.rotation ?? focus.rotation ?? 0,
    );
    if (placing && draft) {
      useEdit.setState({ draft: { ...draft, rotation } });
      playInteractionSound('edit.preview');
    } else if (selected) {
      const verdict = checkPlacement({ ...selected, rotation });
      if (!verdict.ok) {
        toast(verdict.reason);
        playInteractionSound('action.reject');
        return;
      }
      await save(selected.id, { rotation }, 'edit.rotate', selected.placement_version);
    }
  }
  async function store() {
    if (!useOnline.getState().online || !selected) return;
    const ok = await save(
      selected.id,
      { is_placed: false, tile_x: null, tile_y: null },
      'edit.store',
      selected.placement_version,
    );
    if (ok) useEdit.setState({ selectedId: null });
  }

  // Not editing: the Edit entry lives in the room's action dock (RoomControls), so nothing is drawn here.
  if (!editing) return null;

  return (
    <>
      <div className="absolute inset-x-3 bottom-3 z-10 flex items-end justify-between gap-2">
        <div className="flex min-w-0 flex-1 flex-col items-start gap-2">
          {placingId ? (
            <span
              className="pixel-panel px-2 py-1 text-sm"
              role="status"
              data-testid="edit-item-name"
            >
              <span className="text-xs opacity-70">Placing: </span>
              <strong className="font-pixel">{focusName}</strong>
              <span className="block text-xs">
                {ghost?.reason ?? 'Tap or drag to choose a spot.'}
              </span>
            </span>
          ) : selected ? (
            <span
              className="pixel-panel px-2 py-1 text-sm"
              role="status"
              data-testid="edit-item-name"
            >
              <span className="text-xs opacity-70">Selected: </span>
              <strong className="font-pixel">{focusName}</strong>
              <span className="block text-xs">Drag to move.</span>
            </span>
          ) : (
            <span className="pixel-panel px-2 py-1 text-xs">Tap an item to select it.</span>
          )}
          <div className="flex flex-wrap items-center gap-2">
            {focus && canRotate && (
              <button
                className="pixel-quiet"
                disabled={!online || busy}
                onClick={() => void rotate()}
              >
                Rotate
              </button>
            )}
            {placing && (
              <button
                className="pixel-quiet"
                disabled={!online || busy}
                onClick={() => void flip()}
              >
                Flip
              </button>
            )}
            <button
              className="pixel-quiet"
              onClick={() => {
                useEdit.setState({ inventoryOpen: true });
                playInteractionSound('panel.change');
              }}
            >
              Inventory
            </button>
            {placingId ? (
              <>
                <button
                  className="pixel-quiet"
                  disabled={!online || busy || !ghost?.ok}
                  onClick={() => void place()}
                >
                  Place item
                </button>
                <button className="pixel-quiet" disabled={busy} onClick={cancelPlacing}>
                  Cancel
                </button>
              </>
            ) : selected ? (
              <>
                <button
                  className="pixel-quiet"
                  disabled={!online || busy}
                  onClick={() => void flip()}
                >
                  Flip
                </button>
                <button
                  className="pixel-quiet"
                  disabled={!online || busy}
                  onClick={() => void store()}
                >
                  Store
                </button>
              </>
            ) : null}
          </div>
          {(error || saveError) && (
            <span role="alert" className="pixel-panel px-2 py-1 text-xs">
              {error ?? saveError}
            </span>
          )}
        </div>
        {/* The one primary action while editing, where the thumb is. */}
        <button
          className="pixel-btn shrink-0"
          onClick={() => {
            stopEditing();
            playInteractionSound('panel.change');
          }}
        >
          Done
        </button>
      </div>
      <InventorySheet />
    </>
  );
}
