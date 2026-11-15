import { useHouseWritable } from '../../data/readiness';
import { useAreas } from '../../data/areas';
import { useSession } from '../../data/session';
import { areaStyleContract } from '../../data/areaThemeContract';
import {
  applyAreaStyle,
  areaStyleConflict,
  cancelAreaStyle,
  canStyleArea,
  chooseAreaStyle,
  reviewAreaStyle,
  useAreaStyles,
} from '../../data/areaStyles';
import { beginInteraction } from '../../lib/interaction';
import { openTab } from '../../lib/navigation';
import { SpriteIcon } from '../../ui/SpriteIcon';
import { playInteractionSound } from '../../lib/sound';

export const ROOM_LOOKS = [
  { name: 'Fresh Mint', wall_key: 'wall_mint', floor_key: 'floor_grey' },
  { name: 'Warm Sunshine', wall_key: 'wall_yellow', floor_key: 'floor_default' },
  { name: 'Cool Tiles', wall_key: 'wall_mint', floor_key: 'floor_teal' },
  { name: 'Woodland', wall_key: 'wall_wood', floor_key: 'floor_default' },
] as const;

export function StyleActions({
  inRoom = false,
  onRooms,
}: {
  inRoom?: boolean;
  onRooms?: () => void;
}) {
  const { draft, request, error } = useAreaStyles();
  const a = useAreas(),
    room = useSession((s) => s.room);
  const writable = useHouseWritable();
  if (!draft) return null;
  const active = a.areas.find((area) => area.id === draft.areaId);
  const conflict = areaStyleConflict();
  const confirmed = room && active ? areaStyleContract(room, active) : null;
  const unchanged =
    confirmed?.status === 'modern' &&
    confirmed.style.wall_key === draft.wall_key &&
    confirmed.style.floor_key === draft.floor_key;
  async function apply() {
    const sound = beginInteraction();
    const result = await applyAreaStyle();
    if (result !== 'stale') sound(result === 'saved' ? 'room.theme' : 'action.reject');
  }
  return (
    <section aria-label="Style preview" className="pixel-panel space-y-2 p-3 text-sm">
      <p className="font-pixel text-lg">Preview for {active?.name ?? 'this room'}</p>
      <p>Only you see this preview. Apply to share it.</p>
      {conflict && (
        <p role="status">
          This room changed. Preview paused. Review the saved style before applying yours.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="flex flex-wrap gap-2">
        {onRooms && (
          <button
            className="pixel-quiet min-h-11"
            onClick={() => {
              onRooms();
              playInteractionSound('panel.change');
            }}
          >
            Rooms
          </button>
        )}
        {!inRoom && (
          <button
            className="pixel-btn min-h-11"
            disabled={!!request || conflict || !writable}
            onClick={() => openTab('room')}
          >
            Try in room
          </button>
        )}
        {conflict ? (
          <button
            className="pixel-btn min-h-11"
            disabled={!!request || !writable || !canStyleArea()}
            onClick={reviewAreaStyle}
          >
            Review my preview
          </button>
        ) : (
          <button
            className="pixel-btn min-h-11"
            disabled={!!request || !writable || unchanged}
            onClick={() => void apply()}
          >
            {request ? 'Applying…' : 'Apply style'}
          </button>
        )}
        <button className="pixel-btn min-h-11" disabled={!!request} onClick={cancelAreaStyle}>
          Cancel
        </button>
        {inRoom && (
          <button
            className="pixel-btn min-h-11"
            disabled={!!request}
            onClick={() => openTab('shop')}
          >
            Choose styles
          </button>
        )}
      </div>
    </section>
  );
}

export function StyleShortcuts() {
  const a = useAreas(),
    room = useSession((s) => s.room),
    state = useAreaStyles();
  const writable = useHouseWritable();
  const disabled = !writable || !canStyleArea() || !!state.request || areaStyleConflict();
  return (
    <div className="space-y-3">
      <fieldset disabled={disabled}>
        <legend className="mb-2 font-pixel">Ready-made looks · free</legend>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {ROOM_LOOKS.map((look) => (
            <button
              key={look.name}
              className="pixel-panel flex min-h-11 flex-col items-center p-2 disabled:opacity-50"
              onClick={() => chooseAreaStyle(look)}
              aria-label={`Preview ${look.name}`}
            >
              <span className="flex">
                <SpriteIcon itemKey={look.wall_key} box={36} />
                <SpriteIcon itemKey={look.floor_key} box={36} />
              </span>
              <span className="font-pixel text-sm">{look.name}</span>
            </button>
          ))}
        </div>
      </fieldset>
      <label className="flex flex-wrap items-center gap-2 text-sm">
        Copy style from
        <select
          aria-label="Copy style from"
          className="min-h-11 max-w-full border-2 border-ink bg-mist p-2 text-ink"
          value=""
          disabled={disabled}
          onChange={(e) => {
            const source = a.areas.find((area) => area.id === e.target.value);
            const style = areaStyleContract(room, source ?? null);
            if (style.status === 'modern') chooseAreaStyle(style.style);
          }}
        >
          <option value="">Choose a room</option>
          {a.areas
            .filter(
              (area) =>
                area.id !== a.activeAreaId && (a.expansionEnabled || area.id === a.livingAreaId),
            )
            .map((area) => (
              <option key={area.id} value={area.id}>
                {area.name}
              </option>
            ))}
        </select>
      </label>
    </div>
  );
}
