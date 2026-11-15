import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { useItems } from '../../data/items';
import { useAreas } from '../../data/areas';
import { useFurniturePoses } from '../../data/furniturePoses';
import { useFurnitureUi } from './furnitureUi';
import { furnitureGeometry } from '../../game/furnitureSpots';
import { areaItems } from '../../game/areaItems';
import { CATALOG_BY_KEY } from '../../game/catalog';
import { bus } from '../../game/bus';
import { RoomActionSheet } from './RoomActionSheet';
import { useEdit } from '../decorate/editStore';

/** React owns the reachable 44px controls; Phaser owns walking and pose rendering. */
export function useFurnitureActions(objects?: { show: boolean; rows: ReactNode }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const [openedEpoch, setOpenedEpoch] = useState<string | null>(null);
  const editing = useEdit((s) => s.editing);
  const pending = useRef<{ item: string; epoch: string } | null>(null);
  const inventory = useItems((s) => s.items),
    area = useAreas();
  const live = useFurniturePoses(),
    activity = useFurnitureUi((s) => s.activity);
  const active = activity?.epoch === area.viewEpoch ? activity : null;
  if (open && (openedEpoch !== area.viewEpoch || editing)) setOpen(false);
  useEffect(() => {
    const hidden = () => {
      if (document.visibilityState === 'hidden') close();
    };
    document.addEventListener('visibilitychange', hidden);
    return () => document.removeEventListener('visibilitychange', hidden);
  }, [close]);
  useLayoutEffect(() => {
    if (open || !pending.current) return;
    const request = pending.current;
    pending.current = null;
    // Phaser cancels interactions while any modal is present. Dispatch only
    // after React has removed this chooser from the DOM, including fast grants.
    if (request.epoch === area.viewEpoch) bus.emit('furnitureRequest', request);
  }, [open, area.viewEpoch]);
  const choices = areaItems(inventory, area.activeAreaId, area.status === 'legacy').flatMap(
    (item) => {
      const geometry = furnitureGeometry(item);
      if (!geometry) return [];
      const taken = live.claims.filter(
        (c) => c.item === item.id && c.placement === geometry.fingerprint,
      ).length;
      return [{ item, geometry, taken }];
    },
  );
  const label = active
    ? active.status === 'posed'
      ? 'Stand up'
      : 'Cancel'
    : objects?.show
      ? 'Interact'
      : 'Relax';
  const onClick = () => {
    if (active) bus.emit('furnitureLeave', { epoch: area.viewEpoch });
    else {
      setOpenedEpoch(area.viewEpoch);
      setOpen(true);
    }
  };
  const sheet = open ? (
    <RoomActionSheet title={objects?.show ? 'Interact' : 'Sit or sleep'} onClose={close}>
      {objects?.show && (
        <>
          <h3 className="mb-2 font-pixel">Objects</h3>
          {objects.rows}
          <h3 className="mb-2 mt-4 font-pixel">Rest</h3>
        </>
      )}
      <p className="mb-3 text-sm">
        Choose a free spot. You can stand up or tap the floor to move away.
      </p>
      {!live.ready && (
        <p role="status" className="mb-3 text-sm">
          {live.reason}
        </p>
      )}
      <div className="space-y-2">
        {choices.map(({ item, geometry, taken }) => (
          <button
            key={item.id}
            className="pixel-quiet flex min-h-[44px] w-full items-center justify-between gap-3 px-3 py-2 text-left"
            disabled={!live.ready || taken >= geometry.spots.length}
            onClick={() => {
              pending.current = { item: item.id, epoch: area.viewEpoch };
              setOpen(false);
            }}
          >
            <span>
              {geometry.action === 'sleep' ? 'Sleep' : 'Sit'} — {CATALOG_BY_KEY[item.item_key].name}
            </span>
            <span className="text-xs">
              {taken >= geometry.spots.length ? 'Taken' : `${geometry.spots.length - taken} free`}
            </span>
          </button>
        ))}
        {!choices.length && <p className="text-sm">No usable seats or beds in this room yet.</p>}
      </div>
    </RoomActionSheet>
  ) : null;
  return {
    show: choices.length > 0 || !!active || !!objects?.show,
    label,
    name: active ? label : objects?.show ? 'Interact' : 'Sit or sleep',
    disabled: false, // The chooser explains unavailability; its actual pose actions stay disabled.
    title: !active && !live.ready ? (live.reason ?? undefined) : undefined,
    onClick,
    sheet,
    status: active
      ? `${active.status === 'waiting' ? 'Waiting for' : active.status === 'approaching' ? 'Walking to' : 'Relaxing on'} ${active.name}`
      : null,
  };
}
