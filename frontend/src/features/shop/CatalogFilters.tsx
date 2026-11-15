import { COLLECTIONS, type Collection } from '../../game/collections';
import { filterActive, NO_FILTER, type CatalogFilter } from '../../game/catalogFilter';

const chip = (on: boolean) =>
  `min-h-11 shrink-0 border-2 border-ink px-3 font-pixel text-sm ${on ? 'bg-butter text-ink' : 'bg-mist text-ink'}`;

/**
 * Search and room chips for a list of furniture or decor (#116), shared by the Shop and the Inventory. `rooms`
 * are the rooms that have a piece in the list, `shown` and `total` make a filter say how much it is hiding.
 */
export function CatalogFilters({
  label,
  filter,
  onChange,
  rooms,
  favouriteCount,
  shown,
  total,
}: {
  label: string;
  filter: CatalogFilter;
  onChange: (next: CatalogFilter) => void;
  rooms: readonly Collection[];
  favouriteCount: number;
  shown: number;
  total: number;
}) {
  const active = filterActive(filter);
  const showRooms = COLLECTIONS.filter((room) => rooms.includes(room));
  return (
    <div className="space-y-2 px-4 pb-2">
      <div className="flex items-center gap-2">
        <input
          type="search"
          value={filter.query}
          onChange={(event) => onChange({ ...filter, query: event.target.value })}
          placeholder={`Search ${label}`}
          aria-label={`Search ${label}`}
          className="min-h-11 min-w-0 flex-1 border-2 border-ink bg-white px-2 text-base text-ink"
        />
        {filter.query !== '' && (
          <button
            type="button"
            className="pixel-quiet min-h-11"
            aria-label="Clear search"
            onClick={() => onChange({ ...filter, query: '' })}
          >
            Clear
          </button>
        )}
      </div>
      <div className="flex gap-2 overflow-x-auto" role="group" aria-label="Filter by room">
        <button
          type="button"
          className={chip(filter.collection === null && !filter.favouritesOnly)}
          aria-pressed={filter.collection === null && !filter.favouritesOnly}
          onClick={() => onChange({ ...filter, collection: null, favouritesOnly: false })}
        >
          All
        </button>
        <button
          type="button"
          className={chip(filter.favouritesOnly)}
          aria-pressed={filter.favouritesOnly}
          onClick={() => onChange({ ...filter, collection: null, favouritesOnly: true })}
        >
          ★ Favourites ({favouriteCount})
        </button>
        {showRooms.map((room) => (
          <button
            key={room}
            type="button"
            className={chip(filter.collection === room)}
            aria-pressed={filter.collection === room}
            onClick={() => onChange({ ...filter, collection: room, favouritesOnly: false })}
          >
            {room}
          </button>
        ))}
      </div>
      {active && (
        <p className="text-sm" role="status">
          {shown === 0 ? 'Nothing matches. ' : `Showing ${shown} of ${total}. `}
          <button type="button" className="underline" onClick={() => onChange(NO_FILTER)}>
            Show everything
          </button>
        </p>
      )}
    </div>
  );
}

/** The star on a piece: a 44px toggle, personal to this account on this device. */
export function FavouriteStar({
  name,
  on,
  onToggle,
}: {
  name: string;
  on: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      className="absolute right-0 top-0 flex h-11 w-11 items-center justify-center text-xl text-ink"
      aria-label={`Favourite ${name}`}
      aria-pressed={on}
      onClick={onToggle}
    >
      <span aria-hidden>{on ? '★' : '☆'}</span>
    </button>
  );
}
