import { create } from 'zustand';
import { useItems } from '../../data/items';
import type { Rotation } from '../../game/catalog';
import { playInteractionSound } from '../../lib/sound';

export type Ghost = { x: number; y: number; ok: boolean; reason: string | null };

type EditState = {
  editing: boolean;
  selectedId: string | null; // an already-placed item
  placingId: string | null; // an inventory item being placed
  ghost: Ghost | null; // where the item would land (set by the scene)
  inventoryOpen: boolean;
  draft: { rotation: Rotation; flipped: boolean; version?: number } | null;
};

export const useEdit = create<EditState>(() => ({
  editing: false,
  selectedId: null,
  placingId: null,
  ghost: null,
  inventoryOpen: false,
  draft: null,
}));

export const startEditing = () => useEdit.setState({ editing: true });
export const stopEditing = () =>
  useEdit.setState({
    editing: false,
    selectedId: null,
    placingId: null,
    ghost: null,
    inventoryOpen: false,
    draft: null,
  });
export const startPlacing = (itemId: string) => {
  const item = useItems.getState().items.find((row) => row.id === itemId);
  useEdit.setState({
    placingId: itemId,
    selectedId: null,
    ghost: null,
    inventoryOpen: false,
    draft: item
      ? { rotation: item.rotation ?? 0, flipped: item.flipped, version: item.placement_version }
      : null,
  });
  if (item) playInteractionSound('edit.select');
};
export const cancelPlacing = () => useEdit.setState({ placingId: null, ghost: null, draft: null });

// Tiny toast store so any module can show a short message.
type ToastState = { message: string | null };
export const useToast = create<ToastState>(() => ({ message: null }));
let toastTimer: ReturnType<typeof setTimeout> | undefined;
export function toast(message: string) {
  useToast.setState({ message });
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => useToast.setState({ message: null }), 3000);
}
