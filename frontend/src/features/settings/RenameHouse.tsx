import { useState } from 'react';
import { HOUSE_NAME_MAX, NAME_HINT, renameHouse, validHouseName } from '../../data/house';
import { useHouseWritable } from '../../data/readiness';
import { useSession } from '../../data/session';
import { OFFLINE_HINT } from '../../lib/online';

/** The house name in Settings, with a way to change it. */
export function RenameHouse() {
  const room = useSession((s) => s.room);
  const online = useHouseWritable();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!room) return null;

  const trimmed = name.trim();
  const unchanged = trimmed === room.name;
  const canSave = online && !busy && !unchanged && validHouseName(trimmed);

  function start() {
    setName(room!.name);
    setError(null);
    setEditing(true);
  }
  function cancel() {
    if (busy) return;
    setEditing(false);
    setError(null);
  }
  async function save() {
    if (!canSave || !room) return;
    setBusy(true);
    setError(null);
    const problem = await renameHouse(room.id, name);
    setBusy(false);
    if (problem) setError(problem);
    else setEditing(false);
  }

  if (!editing)
    return (
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-pixel text-lg">{room.name}</h2>
        <button
          className="pixel-btn"
          onClick={start}
          disabled={!online}
          title={online ? undefined : OFFLINE_HINT}
        >
          Rename
        </button>
      </div>
    );

  return (
    <form
      className="space-y-2"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <label className="block text-sm">
        House name
        <input
          autoFocus
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => e.key === 'Escape' && cancel()}
          maxLength={HOUSE_NAME_MAX}
          enterKeyHint="done"
          className="w-full border-2 border-ink bg-white p-2 text-base text-ink"
        />
      </label>
      {!validHouseName(trimmed) && name.length > 0 && <p className="text-xs">{NAME_HINT}</p>}
      {error && (
        <p className="text-sm text-berry-strong" role="alert">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <button className="pixel-btn" type="submit" disabled={!canSave}>
          {busy ? 'Saving...' : 'Save'}
        </button>
        <button className="pixel-btn" type="button" onClick={cancel} disabled={busy}>
          Cancel
        </button>
      </div>
    </form>
  );
}
