import { useAreas } from '../../data/areas';
import { useSession } from '../../data/session';
import { useHouseWritable } from '../../data/readiness';
import {
  areaStyleConflict,
  canStyleArea,
  chooseAreaStyle,
  useAreaStyles,
} from '../../data/areaStyles';
import { resolveAreaStyle } from '../../data/areaThemeContract';
import { entriesOfKind } from '../../game/catalog';
import { RoomNavigator } from '../room/RoomNavigator';
import { SpriteIcon } from '../../ui/SpriteIcon';
import { StyleActions, StyleShortcuts } from './StyleControls';

export function RoomStyleShop({ kind }: { kind: 'wall' | 'floor' }) {
  const a = useAreas(),
    room = useSession((s) => s.room),
    state = useAreaStyles();
  const writable = useHouseWritable();
  const area = a.areas.find((value) => value.id === a.activeAreaId) ?? null;
  const confirmed = resolveAreaStyle(room, area),
    field = kind === 'wall' ? 'wall_key' : 'floor_key';
  const disabled = !writable || !canStyleArea() || !!state.request || areaStyleConflict();
  const selected = state.draft?.[field] ?? confirmed[field];
  return (
    <>
      {/* Keep the sheet host outside clipped pixel panels and scrolling content. */}
      <div className="mx-4 mb-3 flex shrink-0 flex-wrap items-center justify-between gap-2 border-2 border-ink bg-mist p-3 text-ink">
        <h2 className="min-w-0 break-words font-pixel text-lg">
          {kind === 'wall' ? 'Walls' : 'Floors'} for: {area?.name ?? 'Room'}
        </h2>
        <RoomNavigator inline />
      </div>
      {state.draft && (
        <div className="mx-4 mb-3 max-h-[42%] shrink-0 overflow-y-auto">
          <StyleActions />
        </div>
      )}
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 pb-4 text-ink">
        {!writable && (
          <p className="text-mist" role="status">
            Reconnect and load your house to try or apply styles.
          </p>
        )}
        {writable && !canStyleArea() && (
          <p className="text-mist" role="status">
            Room styles are unavailable until this room finishes updating.
          </p>
        )}
        {!state.draft && state.error && (
          <p className="text-mist" role="alert">
            {state.error}
          </p>
        )}
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {entriesOfKind(kind)
            .filter((entry) => entry.price === 0)
            .map((entry) => (
              <li
                key={entry.key}
                className="pixel-panel flex flex-col items-center gap-2 p-3 text-center text-sm"
              >
                <SpriteIcon itemKey={entry.key} box={56} />
                <span className="font-pixel">{entry.name}</span>
                <button
                  className="pixel-btn min-h-11 w-full"
                  disabled={disabled || selected === entry.key}
                  onClick={() => chooseAreaStyle({ [field]: entry.key })}
                >
                  {selected === entry.key ? (state.draft ? 'Previewing' : 'In use') : 'Preview'}
                </button>
              </li>
            ))}
        </ul>
        <div className="pixel-panel p-3">
          <StyleShortcuts />
        </div>
      </div>
    </>
  );
}
