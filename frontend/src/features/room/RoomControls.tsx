import { useEffect, useState, type ReactNode } from 'react';
import { bus } from '../../game/bus';
import { OFFLINE_HINT, useOnline } from '../../lib/online';
import { startEditing, useEdit } from '../decorate/editStore';
import { GamesSheet } from '../games/GamesSheet';
import { GAME_MODULES } from '../games/registry';
import { NudgeSheet } from './NudgeSheet';
import { playInteractionSound } from '../../lib/sound';

function DockButton({
  icon,
  label,
  name,
  disabled,
  title,
  onClick,
}: {
  icon: ReactNode;
  label: string;
  name: string;
  disabled?: boolean;
  title?: string;
  onClick: () => void;
}) {
  return (
    <button
      className="dock-btn"
      aria-label={name}
      disabled={disabled}
      title={title}
      onClick={() => {
        onClick();
        playInteractionSound('panel.change');
      }}
    >
      <span className="dock-icon" aria-hidden>
        {icon}
      </span>
      <span aria-hidden>{label}</span>
    </button>
  );
}

/**
 * Everything you can do from the room, in one place: Nudge, Games and Edit in a quiet dock above the tab
 * bar. Pink is kept for the one primary action (Done, while editing). Rooms is the chip at the top-left,
 * and the edit toolbar replaces this dock in Edit mode. See docs/ROOM_CONTROLS_DESIGN.md.
 */
export function RoomControls({ partnerName }: { partnerName?: string }) {
  const editing = useEdit((s) => s.editing);
  const online = useOnline((s) => s.online);
  const [nudgeOpen, setNudgeOpen] = useState(false);
  const [gamesOpen, setGamesOpen] = useState(false);
  const hasGames = GAME_MODULES.length > 0;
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
