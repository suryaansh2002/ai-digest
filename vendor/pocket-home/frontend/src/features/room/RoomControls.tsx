import { useEffect, useState } from 'react';
import { bus } from '../../game/bus';
import { OFFLINE_HINT, useOnline } from '../../lib/online';
import { startEditing, useEdit } from '../decorate/editStore';
import { GamesSheet } from '../games/GamesSheet';
import { GAME_MODULES } from '../games/registry';
import { NudgeSheet } from './NudgeSheet';
import { playInteractionSound } from '../../lib/sound';
import { useFurnitureActions } from './useFurnitureActions';
import { DockButton } from './DockButton';
import { useObjectActions } from './useObjectActions';

/**
 * Everything you can do from the room, in one place: Nudge, Games and Edit in a quiet dock above the tab
 * bar. Rooms joins the thumb dock; the top room name is an orientation label.
 * The edit toolbar replaces this dock in Edit mode. See docs/ROOM_CONTROLS_DESIGN.md.
 */
export function RoomControls({
  partnerName,
  onRooms,
}: {
  partnerName?: string;
  onRooms?: () => void;
}) {
  const editing = useEdit((s) => s.editing);
  const online = useOnline((s) => s.online);
  const [nudgeOpen, setNudgeOpen] = useState(false);
  const [gamesOpen, setGamesOpen] = useState(false);
  const hasGames = GAME_MODULES.length > 0;
  const objects = useObjectActions();
  const furniture = useFurnitureActions(objects);
  // Tapping a card table in the room opens the same Games screen as the dock button (#24).
  useEffect(() => {
    const off = bus.on('launch', ({ target }) => {
      if (target !== 'games' || !hasGames) return;
      setGamesOpen(true);
      playInteractionSound('panel.change');
    });
    return () => void off();
  }, [hasGames]);
  if (editing) return null;
  const offline = online ? undefined : OFFLINE_HINT;
  return (
    <>
      <div className="room-dock">
        <div className="pixel-dock pointer-events-auto" role="toolbar" aria-label="Room actions">
          {onRooms && <DockButton icon="🏠" label="Rooms" name="Rooms" onClick={onRooms} />}
          {furniture.show && (
            <DockButton
              icon="🛋️"
              label={furniture.label}
              name={furniture.name}
              disabled={furniture.disabled}
              title={furniture.title}
              onClick={furniture.onClick}
            />
          )}
          {partnerName && (
            <DockButton
              icon="💗"
              label="Nudge"
              name="Nudge"
              disabled={!online}
              title={offline}
              onClick={() => setNudgeOpen(true)}
            />
          )}
          {hasGames && (
            <DockButton icon="🎲" label="Games" name="Games" onClick={() => setGamesOpen(true)} />
          )}
          <DockButton
            icon="✏️"
            label="Edit"
            name="Edit room"
            disabled={!online}
            title={offline}
            onClick={startEditing}
          />
        </div>
      </div>
      {furniture.status && (
        <span className="sr-only" role="status">
          {furniture.status}
        </span>
      )}
      {furniture.sheet}
      {objects.sheet}
      {partnerName && (
        <NudgeSheet
          open={nudgeOpen}
          onClose={() => setNudgeOpen(false)}
          partnerName={partnerName}
        />
      )}
      {hasGames && <GamesSheet open={gamesOpen} onClose={() => setGamesOpen(false)} />}
    </>
  );
}
