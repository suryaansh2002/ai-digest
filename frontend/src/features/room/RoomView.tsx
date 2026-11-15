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
import { PartnerActions } from './PartnerActions';
import { hidePartnerActions } from './partnerUi';
import { hidePetActions } from '../pets/petUi';
import { playInteractionSound, resetAudioScope } from '../../lib/sound';
import { useItems } from '../../data/items';
import { useEdit } from '../decorate/editStore';
import { currentAreaStyle, useAreaStyles } from '../../data/areaStyles';
import { StyleActions } from '../shop/StyleControls';
import { useRoomTransition } from './useRoomTransition';
import { SleepScreen } from './SleepScreen';

// Short drops (Wi-Fi/cellular handoff, resuming the app) recover in about a second: don't flash for those.
const RECONNECT_BANNER_DELAY_MS = 2500;

/** Hosts the Phaser canvas. Phaser is loaded on demand so the app shell opens fast. */
export function RoomView({ active = true }: { active?: boolean }) {
  const host = useRef<HTMLDivElement>(null);
  const game = useRef<RoomGame | null>(null);
  const { profile, room, members, fromSnapshot } = useSession();
  const partner = members.find((m) => m.id !== profile?.id);
  const areas = useAreas();
  const inventoryError = useItems((state) => state.error);
  const editing = useEdit((state) => state.editing);
  const draft = useAreaStyles((s) => s.draft);
  const style = currentAreaStyle();
  const showReconnecting = useAfterDelay(
    useLive((s) => s.connection) === 'reconnecting',
    RECONNECT_BANNER_DELAY_MS,
  );
  const [ready, setReady] = useState(false);
  useRoomTransition(host, active, ready);
  const roomName =
    areas.areas.find((area) => area.id === areas.activeAreaId)?.name ?? 'Living room';
  const roomsAvailable = areas.status !== 'legacy' && areas.areas.length > 0;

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
        wallKey: currentAreaStyle().wall_key,
        floorKey: currentAreaStyle().floor_key,
        viewActive: active,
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
      hidePartnerActions();
      resetAudioScope();
      game.current?.destroy();
      game.current = null;
    };
    // Boot once per room; later changes are pushed in by the effects below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [room?.id, profile?.id]);

  useEffect(() => {
    game.current?.scene.setThemes(style.wall_key, style.floor_key);
  }, [style.wall_key, style.floor_key, ready]);

  useEffect(() => {
    game.current?.scene.setViewActive(active);
    if (!active) {
      stopEditing();
      hidePetActions();
      hidePartnerActions();
    }
  }, [active, ready]);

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
    <div className="relative flex h-full w-full flex-col bg-dusk">
      <RoomNavigator enabled={active}>
        {(openRooms) => (
          <>
            <div className="relative min-h-0 flex-1">
              <div
                ref={host}
                data-testid="room-canvas-host"
                className="h-full w-full"
                style={{ touchAction: 'none' }}
              />
              {!ready && (
                <div
                  className="skeleton absolute inset-0 flex items-center justify-center"
                  role="status"
                  aria-label="Loading your room"
                >
                  <span className="pixel-panel px-4 py-2 font-pixel">Loading your room...</span>
                </div>
              )}
              {ready && active && (
                <RoomChip
                  label={
                    areas.status === 'legacy'
                      ? fromSnapshot
                        ? 'Saved living room · read only'
                        : 'House update in progress · read only. Reload in a moment.'
                      : roomName
                  }
                  onOpen={roomsAvailable ? openRooms : undefined}
                />
              )}
              {inventoryError && !editing && (
                <p
                  role="alert"
                  className="pixel-panel absolute inset-x-3 top-14 z-10 px-3 py-2 text-sm"
                >
                  {inventoryError}
                </p>
              )}
              {ready && active && !draft && (
                <RoomControls
                  partnerName={partner?.display_name}
                  onRooms={roomsAvailable ? openRooms : undefined}
                />
              )}
              {ready && active && !draft && <PetActions />}
              {ready && active && !draft && <PartnerActions partnerName={partner?.display_name} />}
              {ready && active && !draft && <EditOverlay />}
              {ready && active && !draft && !editing && <SleepScreen />}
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
            {active && draft && (
              <div className="max-h-[42%] shrink-0 overflow-y-auto p-2">
                <StyleActions inRoom onRooms={roomsAvailable ? openRooms : undefined} />
              </div>
            )}
          </>
        )}
      </RoomNavigator>
    </div>
  );
}

/** The room name, top left. Tapping it opens the room list (the same sheet as the dock's Rooms), so it also works in Edit. */
function RoomChip({ label, onOpen }: { label: string; onOpen?: () => void }) {
  const className =
    'pixel-chip room-chip absolute left-3 top-3 z-10 max-w-[70%] min-h-11 truncate text-sm';
  if (!onOpen)
    return (
      <p className={`${className} pointer-events-none`} aria-label="Current room">
        {label}
      </p>
    );
  return (
    <button
      className={`${className} room-chip-button`}
      aria-label="Current room"
      aria-haspopup="dialog"
      title="Change room"
      onClick={() => {
        onOpen();
        playInteractionSound('panel.change');
      }}
    >
      {label}
    </button>
  );
}
