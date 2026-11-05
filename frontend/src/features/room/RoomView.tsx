import { useEffect, useRef, useState } from 'react';
import { useLive } from '../../data/live';
import { useSession } from '../../data/session';
import { useAfterDelay } from '../../lib/useAfterDelay';
import type { RoomGame } from '../../game/createGame';
import { DebugOverlay } from './DebugOverlay';
import { EditOverlay } from '../decorate/EditOverlay';
import { stopEditing } from '../decorate/editStore';
import { useAreas } from '../../data/areas';
import { RoomControls } from './RoomControls';
import { RoomNavigator } from './RoomNavigator';
import { PetActions } from '../pets/PetActions';
import { hidePetActions } from '../pets/petUi';
import { resetAudioScope } from '../../lib/sound';
import { useItems } from '../../data/items';
import { useEdit } from '../decorate/editStore';

// Short drops (Wi-Fi/cellular handoff, resuming the app) recover in about a second: don't flash for those.
const RECONNECT_BANNER_DELAY_MS = 2500;

/** Hosts the Phaser canvas. Phaser is loaded on demand so the app shell opens fast. */
export function RoomView() {
  const host = useRef<HTMLDivElement>(null);
  const game = useRef<RoomGame | null>(null);
  const { profile, room, members } = useSession();
  const partner = members.find((m) => m.id !== profile?.id);
  const areas = useAreas();
  const inventoryError = useItems((state) => state.error);
  const editing = useEdit((state) => state.editing);
  const living = areas.status === 'legacy' || areas.activeAreaId === areas.livingAreaId;
  const showReconnecting = useAfterDelay(
    useLive((s) => s.connection) === 'reconnecting',
    RECONNECT_BANNER_DELAY_MS,
  );
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!host.current || !profile || !room) return;
    let cancelled = false;
    void (async () => {
      await document.fonts.load('8px "Pixelify Sans"').catch(() => undefined);
      const { createRoomGame } = await import('../../game/createGame');
      if (cancelled || !host.current) return;
      game.current = createRoomGame(host.current, {
        me: {
          user_id: profile.id,
          display_name: profile.display_name,
          character_key: profile.character_key,
          accent_color: profile.accent_color,
        },
        onReady: () => !cancelled && setReady(true),
        wallKey: living ? room.wall_key : 'wall_default',
        floorKey: living ? room.floor_key : 'floor_default',
        areaId: useAreas.getState().activeAreaId,
        livingAreaId: useAreas.getState().livingAreaId,
        viewEpoch: useAreas.getState().viewEpoch,
        legacy: useAreas.getState().status === 'legacy',
      });
    })();
    return () => {
      cancelled = true;
      setReady(false);
      stopEditing();
      hidePetActions();
      resetAudioScope();
      game.current?.destroy();
      game.current = null;
    };
    // Boot once per room; later changes are pushed in by the effects below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [room?.id, profile?.id]);

  useEffect(() => {
    game.current?.scene.setThemes(
      living ? (room?.wall_key ?? 'wall_default') : 'wall_default',
      living ? (room?.floor_key ?? 'floor_default') : 'floor_default',
    );
  }, [room?.wall_key, room?.floor_key, living, areas.activeAreaId]);

  useEffect(() => {
    if (!profile) return;
    game.current?.scene.setMe({
      user_id: profile.id,
      display_name: profile.display_name,
      character_key: profile.character_key,
      accent_color: profile.accent_color,
    });
  }, [profile]);

  return (
    <div className="relative h-full w-full bg-dusk">
      <div ref={host} className="h-full w-full" style={{ touchAction: 'none' }} />
      {!ready && (
        <div
          className="skeleton absolute inset-0 flex items-center justify-center"
          role="status"
          aria-label="Loading your room"
        >
          <span className="pixel-panel px-4 py-2 font-pixel">Loading your room...</span>
        </div>
      )}
      {ready && <EditOverlay />}
      {inventoryError && !editing && (
        <p role="alert" className="pixel-panel absolute inset-x-3 top-14 z-10 px-3 py-2 text-sm">
          {inventoryError}
        </p>
      )}
      {ready && <RoomNavigator />}
      {ready && <RoomControls partnerName={partner?.display_name} />}
      {ready && <PetActions />}
      <DebugOverlay getFps={() => game.current?.fps() ?? 0} />
      {showReconnecting && (
        <p
          className="pixel-btn pointer-events-none absolute left-1/2 top-2 -translate-x-1/2 text-sm leading-[44px]"
          role="status"
        >
          Reconnecting...
        </p>
      )}
    </div>
  );
}
