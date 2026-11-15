import { useHouseWritable } from '../../data/readiness';
import { itemBusy, updateItem, useItems } from '../../data/items';
import { useSession } from '../../data/session';
import { nextItemRotation, supportedRotations } from '../../game/itemPose';
import { rotationNote, rotationNoteText } from '../../game/rotationDecisions';
import { checkPlacement } from '../../game/placementGuard';
import { CATALOG_BY_KEY } from '../../game/catalog';
import { useOnline } from '../../lib/online';
import { captureAudioScope, playInteractionSound } from '../../lib/sound';
import type { InteractionCue } from '../../lib/soundPalette';
import { DockButton } from '../room/DockButton';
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
  // Why this piece cannot turn, in words, shown under its name so it is readable on a phone (no hover there).
  const noTurnNote =
    rotationEnabled && focus ? rotationNote(CATALOG_BY_KEY[focus.item_key]) : undefined;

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

  // Rotate is always on the bar; when it cannot work it says why instead of disappearing.
  const rotateReason = !rotationEnabled
    ? 'Turning furniture is not switched on for this house yet.'
    : !focus
      ? 'Select a piece to turn it.'
      : !canRotate
        ? noTurnNote
          ? rotationNoteText(noTurnNote)
          : "This piece can't turn yet."
        : undefined;
  const disabledByState = !online || busy;

  return (
    <>
      {/* Floats over the room like the dock, so the room itself never moves or resizes when Edit opens. */}
      <div className="room-edit" role="toolbar" aria-label="Furniture editing">
        {(error || saveError) && (
          <span role="alert" className="pixel-panel px-2 py-1 text-xs">
            {error ?? saveError}
          </span>
        )}
        <div className="room-edit-top">
          <span
            className="pixel-panel room-edit-note px-2 py-1 text-xs"
            role="status"
            data-testid="edit-item-name"
          >
            {placingId ? (
              <>
                <span className="opacity-70">Placing: </span>
                <strong className="font-pixel">{focusName}</strong>
                <span className="block">{ghost?.reason ?? 'Tap or drag to choose a spot.'}</span>
                {noTurnNote && <span className="block">{rotationNoteText(noTurnNote)}</span>}
              </>
            ) : selected ? (
              <>
                <span className="opacity-70">Selected: </span>
                <strong className="font-pixel">{focusName}</strong>
                <span className="block">Drag to move.</span>
                {noTurnNote && <span className="block">{rotationNoteText(noTurnNote)}</span>}
              </>
            ) : (
              'Tap an item to select it.'
            )}
          </span>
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
        <div className="pixel-dock pointer-events-auto">
          <DockButton
            icon="🔄"
            label="Rotate"
            name="Rotate"
            disabled={!canRotate || disabledByState}
            title={rotateReason}
            silent
            onClick={() => void rotate()}
          />
          {(placing || selected) && (
            <DockButton
              icon="↔️"
              label="Flip"
              name="Flip"
              disabled={disabledByState}
              silent
              onClick={() => void flip()}
            />
          )}
          <DockButton
            icon="🎒"
            label="Inventory"
            name="Inventory"
            onClick={() => useEdit.setState({ inventoryOpen: true })}
          />
          {placingId ? (
            <>
              <DockButton
                icon="✅"
                label="Place"
                name="Place item"
                disabled={disabledByState || !ghost?.ok}
                silent
                onClick={() => void place()}
              />
              <DockButton
                icon="✖️"
                label="Cancel"
                name="Cancel"
                disabled={busy}
                silent
                onClick={cancelPlacing}
              />
            </>
          ) : selected ? (
            <DockButton
              icon="📦"
              label="Store"
              name="Store"
              disabled={disabledByState}
              silent
              onClick={() => void store()}
            />
          ) : null}
        </div>
      </div>
      <InventorySheet />
    </>
  );
}
