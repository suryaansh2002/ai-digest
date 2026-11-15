import type { ReactNode } from 'react';
import { BottomSheet } from '../../ui/BottomSheet';
import { useRoomDialog } from './useRoomDialog';

/** Mount only while open, so the shared focus hook attaches to a real panel. */
export function RoomActionSheet({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialog = useRoomDialog(onClose);
  return (
    <BottomSheet open title={title} onClose={onClose} containerRef={dialog} preserveFurniture>
      {children}
    </BottomSheet>
  );
}
