import { memo } from 'react';
import { SpriteIcon } from '../../ui/SpriteIcon';
import { CATALOG_BY_KEY } from '../../game/catalog';
import type { RoomCardSummary } from './roomCards';

const drawable = (key: string, kind: 'wall' | 'floor') =>
  Object.hasOwn(CATALOG_BY_KEY, key) && CATALOG_BY_KEY[key].kind === kind;

export const RoomCard = memo(function RoomCard({
  summary,
  current,
  unavailable,
  renameDisabled,
  partnerName,
  showArtwork,
  onEnter,
  onRename,
  onGoThere,
}: {
  summary: RoomCardSummary;
  current: boolean;
  unavailable: boolean;
  renameDisabled: boolean;
  partnerName?: string;
  showArtwork: boolean;
  onEnter: (id: string) => void;
  onRename: (id: string) => void;
  onGoThere: (id: string) => void;
}) {
  const { area, description, style, furniture, itemCount } = summary;
  const wall = drawable(style.wall_key, 'wall'),
    floor = drawable(style.floor_key, 'floor');
  return (
    <li className="room-card" data-room-card={area.id} aria-label={`${area.name} (${description})`}>
      <div className="room-card-art" aria-hidden="true">
        {showArtwork && (
          <>
            <span className="flex items-center">
              <SpriteIcon itemKey={wall ? style.wall_key : 'wall_default'} box={42} />
              <SpriteIcon itemKey={floor ? style.floor_key : 'floor_default'} box={42} />
            </span>
            <span className="flex min-w-0 items-center">
              {furniture.map((key) => (
                <SpriteIcon key={key} itemKey={key} box={30} />
              ))}
            </span>
          </>
        )}
      </div>
      <div className="flex min-w-0 flex-wrap items-start gap-2">
        <button
          className="pixel-quiet min-w-0 flex-1 text-left"
          aria-label={`Enter ${area.name} (${description})`}
          aria-current={current ? 'true' : undefined}
          disabled={unavailable}
          onClick={() => onEnter(area.id)}
        >
          <span className="block break-words font-pixel">{area.name}</span>
          <span className="block text-xs">{description}</span>
        </button>
        <button
          className="pixel-quiet"
          aria-label={`Rename ${area.name} (${description})`}
          disabled={renameDisabled}
          onClick={() => onRename(area.id)}
        >
          Rename
        </button>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
        {current && <strong className="text-ink">You are here</strong>}
        <span>
          {itemCount} {itemCount === 1 ? 'item' : 'items'}
        </span>
        {(!wall || !floor) && <span>Some style artwork is unavailable</span>}
        {partnerName && <span className="room-partner-badge">{partnerName}'s selected room</span>}
      </div>
      {partnerName && !current && (
        <button className="pixel-quiet mt-2 w-full" onClick={() => onGoThere(area.id)}>
          Go there
        </button>
      )}
    </li>
  );
});
