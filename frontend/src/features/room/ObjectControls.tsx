import { useItems, itemBusy, type Item } from '../../data/items';
import { CATALOG_BY_KEY } from '../../game/catalog';
import { mediaOptions, selectedMedia, TRACKS } from '../../game/usableObjects';
import { validObjectState } from '../../data/objectContract';
import { bus } from '../../game/bus';
import { useAreas } from '../../data/areas';
import { useSettings } from '../../lib/settings';
import { changeRoomObject } from './objectActions';
import { listenToObject, stopObjectListening, useObjectListening } from './objectListening';

export function ObjectControls({
  objects,
  scope,
  reason,
}: {
  objects: Item[];
  scope: string;
  reason: string | null;
}) {
  const state = useItems(),
    listening = useObjectListening(),
    settings = useSettings();
  return (
    <div className="space-y-3">
      {reason && (
        <p role="status" className="text-sm">
          {reason}
        </p>
      )}
      {objects.map((item) => {
        const known = validObjectState(item, true),
          name = CATALOG_BY_KEY[item.item_key].name,
          pending = !!state.pending[item.id],
          uncertain = !!state.unconfirmed[item.id],
          disabled = !!reason || !known || itemBusy(item.id),
          options = mediaOptions(item.item_key),
          track = selectedMedia(item) as keyof typeof TRACKS;
        return (
          <div key={item.id} className="space-y-2 rounded border border-current/15 p-3">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p>{name}</p>
                <p className="text-xs" aria-live="polite">
                  {pending
                    ? 'Saving…'
                    : uncertain
                      ? 'Checking saved state…'
                      : known
                        ? item.item_key === 'piano'
                          ? 'Local notes'
                          : item.is_on
                            ? 'ON'
                            : 'OFF'
                        : 'State unavailable'}
                </p>
              </div>
              {item.item_key !== 'piano' && (
                <button
                  className="pixel-quiet min-h-11 px-3"
                  disabled={disabled}
                  onClick={() => void changeRoomObject(item.id, scope)}
                  aria-label={`${pending ? 'Saving' : item.is_on ? 'Turn off' : 'Turn on'} ${name}`}
                >
                  {pending ? 'Saving…' : item.is_on ? 'Turn off' : 'Turn on'}
                </button>
              )}
            </div>
            {options && (
              <label className="block text-sm">
                {item.item_key === 'tv' ? 'Channel' : 'Track'} for {name}
                <select
                  className="mt-1 min-h-11 w-full rounded border p-2"
                  aria-label={`${item.item_key === 'tv' ? 'Channel' : 'Track'} for ${name}`}
                  value={known ? (selectedMedia(item) ?? '') : ''}
                  disabled={disabled}
                  onChange={(e) => void changeRoomObject(item.id, scope, e.target.value)}
                >
                  {!known && <option value="">State unavailable</option>}
                  {Object.entries(options).map(([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {item.item_key === 'record_player' && (
              <div className="space-y-2 text-sm">
                <p>Shared power and track; listening is only on this phone.</p>
                <p role="status">
                  {listening.item === item.id ? listening.message : 'Not listening on this phone'}
                </p>
                {listening.item === item.id &&
                (listening.status === 'listening' || listening.status === 'preparing') ? (
                  <button className="pixel-quiet min-h-11 px-3" onClick={stopObjectListening}>
                    Stop listening
                  </button>
                ) : (
                  <button
                    className="pixel-quiet min-h-11 px-3"
                    disabled={
                      disabled ||
                      !item.is_on ||
                      !settings.sound ||
                      settings.effectsVolume === 0 ||
                      (listening.item === item.id && listening.status === 'preparing')
                    }
                    aria-label={`Listen here to ${TRACKS[track] ?? 'music'}`}
                    onClick={() => void listenToObject(item.id)}
                  >
                    Listen here
                  </button>
                )}
                {(!settings.sound || settings.effectsVolume === 0) && (
                  <p>Enable sound and volume in Settings to listen.</p>
                )}
              </div>
            )}
            {item.item_key === 'piano' && (
              <div className="flex gap-2">
                {['C', 'E', 'G'].map((note, index) => (
                  <button
                    key={note}
                    className="pixel-quiet min-h-11 flex-1"
                    disabled={disabled}
                    aria-label={`Play ${note} on ${name}`}
                    onClick={() =>
                      bus.emit('objectNote', {
                        item: item.id,
                        epoch: useAreas.getState().viewEpoch,
                        note: index,
                      })
                    }
                  >
                    {note}
                  </button>
                ))}
              </div>
            )}
          </div>
        );
      })}
      {!objects.length && <p>No usable objects in this room yet.</p>}
    </div>
  );
}
