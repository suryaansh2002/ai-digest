import { updateItem, useItems } from '../../data/items';
import { useOnline } from '../../lib/online';
import { playSound } from '../../lib/sound';
import { cancelPlacing, startEditing, stopEditing, toast, useEdit } from './editStore';
import { InventorySheet } from './InventorySheet';

/** Edit-mode controls drawn over the room canvas. */
export function EditOverlay() {
  const { editing, selectedId, placingId, ghost } = useEdit();
  const items = useItems((s) => s.items);
  const online = useOnline((s) => s.online);
  const selected = items.find((i) => i.id === selectedId);

  async function place() {
    if (!placingId || !ghost?.ok) return;
    const ok = await updateItem(placingId, { is_placed: true, tile_x: ghost.x, tile_y: ghost.y });
    playSound(ok ? 'place' : 'error');
    if (ok) cancelPlacing();
    else toast("Couldn't place that. Try again.");
  }
  async function flip() {
    if (selected && (await updateItem(selected.id, { flipped: !selected.flipped }))) playSound('pop');
  }
  async function store() {
    if (!selected) return;
    useEdit.setState({ selectedId: null });
    const ok = await updateItem(selected.id, { is_placed: false, tile_x: null, tile_y: null });
    playSound(ok ? 'pop' : 'error');
    if (!ok) toast("Couldn't store that. Try again.");
  }

  return (
    <>
      {!editing ? (
        <button className="pixel-btn absolute bottom-3 right-3 z-10" disabled={!online} title={online ? undefined : "You're offline"} onClick={startEditing}>Edit room</button>
      ) : (
        <>
          <button className="pixel-btn absolute right-3 top-3 z-10" onClick={stopEditing}>Done</button>
          <div className="absolute inset-x-3 bottom-3 z-10 flex flex-wrap items-center gap-2">
            <button className="pixel-btn" onClick={() => useEdit.setState({ inventoryOpen: true })}>Inventory</button>
            {placingId ? (
              <>
                <button className="pixel-btn" disabled={!ghost?.ok} onClick={() => void place()}>Place item</button>
                <button className="pixel-btn" onClick={cancelPlacing}>Cancel</button>
                <span className="pixel-panel px-2 py-1 text-xs">{ghost?.reason ?? 'Tap or drag to choose a spot.'}</span>
              </>
            ) : selected ? (
              <>
                <button className="pixel-btn" onClick={() => void flip()}>Flip</button>
                <button className="pixel-btn" onClick={() => void store()}>Store</button>
                <span className="pixel-panel px-2 py-1 text-xs">Drag to move.</span>
              </>
            ) : (
              <span className="pixel-panel px-2 py-1 text-xs">Tap an item to select it.</span>
            )}
          </div>
          <InventorySheet />
        </>
      )}
    </>
  );
}
