import { useRef, useState } from 'react';
import { loadAreas, selectArea, useAreas } from '../../data/areas';
import { playInteractionSound } from '../../lib/sound';
import {
  fetchAreaQuote,
  purchaseArea,
  reconcileAreaPurchase,
  renameArea,
  retryAreaPurchase,
  validAreaName,
  explainAreaError,
} from '../../data/areaPurchases';
import { useHouseWritable } from '../../data/readiness';
import { useSession } from '../../data/session';
import type { AreaQuote } from '../../data/types';
import { BottomSheet } from '../../ui/BottomSheet';

export function RoomNavigator() {
  const a = useAreas(),
    s = useSession(),
    writable = useHouseWritable();
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<'list' | 'add' | 'rename'>('list');
  const [name, setName] = useState('');
  const [template, setTemplate] = useState('bedroom');
  const [renaming, setRenaming] = useState<string | null>(null);
  const [quote, setQuote] = useState<AreaQuote | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const request = useRef(0);
  const active = a.areas.find((area) => area.id === a.activeAreaId);
  const title = mode === 'list' ? 'Rooms' : mode === 'add' ? 'Add a room' : 'Rename room';
  function close() {
    request.current++;
    setOpen(false);
    setError(null);
    setBusy(false);
    setQuote(null);
  }
  function changeName(value: string) {
    request.current++;
    setName(value);
    setQuote(null);
    setError(null);
  }
  async function checkPrice() {
    const id = ++request.current;
    setBusy(true);
    setError(null);
    setQuote(null);
    try {
      const value = await fetchAreaQuote(template);
      if (id === request.current) setQuote(value);
    } catch (e) {
      if (id === request.current)
        setError(e instanceof Error ? e.message : 'Could not load the price.');
    } finally {
      if (id === request.current) setBusy(false);
    }
  }
  async function confirm() {
    if (!quote) return;
    setBusy(true);
    setError(null);
    const result = await purchaseArea(quote, name);
    setBusy(false);
    setError(result);
    if (!result) {
      setMode('list');
      setQuote(null);
    } else if (!useAreas.getState().pending) setQuote(null);
  }
  async function saveName() {
    if (!renaming) return;
    setBusy(true);
    const result = await renameArea(renaming, name);
    setBusy(false);
    setError(result);
    if (!result) setMode('list');
  }
  async function recover(retry: boolean) {
    setBusy(true);
    setError(await (retry ? retryAreaPurchase() : reconcileAreaPurchase()));
    setBusy(false);
    if (!useAreas.getState().pending) {
      setMode('list');
      setQuote(null);
    }
  }
  if (!s.room || !s.profile) return null;
  if (a.status === 'legacy')
    return (
      <p className="pixel-chip absolute left-3 top-3 z-10 min-h-11 text-xs">
        {s.fromSnapshot
          ? 'Saved living room · read only'
          : 'House update in progress · read only. Reload in a moment.'}
      </p>
    );
  return (
    <>
      <div className="absolute left-3 top-3 z-10 max-w-[65%]">
        <button
          className="pixel-chip min-h-11 truncate"
          aria-label="Rooms"
          onClick={() => {
            setMode('list');
            setOpen(true);
          }}
        >
          <span aria-hidden>🏠</span>
          <span className="truncate">{active?.name ?? 'Loading'}</span>
          <span aria-hidden>▾</span>
        </button>
      </div>
      <BottomSheet open={open} title={title} onClose={close}>
        {a.error && (
          <p role="alert">
            {a.error}{' '}
            <button className="pixel-btn" onClick={() => void loadAreas(s.room!, s.profile!.id)}>
              Try again
            </button>
          </p>
        )}
        {(s.fromSnapshot || !a.complete) && (
          <p role="status">Saved rooms are read only until your house reconnects.</p>
        )}
        {error && <p role="alert">{error}</p>}
        {a.purchaseMessage && <p role="status">{a.purchaseMessage}</p>}
        {a.pending ? (
          <div className="space-y-3">
            <p>A purchase for “{a.pending.body.p_name}” needs checking.</p>
            <button
              className="pixel-btn"
              disabled={!writable || busy || a.purchaseBusy}
              onClick={() => void recover(false)}
            >
              Check purchase result
            </button>
            <button
              className="pixel-btn"
              disabled={!writable || busy || a.purchaseBusy}
              onClick={() => void recover(true)}
            >
              Retry same purchase for {a.pending.body.p_expected_price} coins
            </button>
          </div>
        ) : mode === 'list' ? (
          <>
            <p className="mb-2">
              {a.areas.length} / {a.policy?.max_total_rooms ?? '…'} rooms
            </p>
            <ul className="space-y-2">
              {a.areas.map((area) => {
                const label =
                  a.templates.find((t) => t.key === area.template_key)?.name ??
                  area.template_key.replaceAll('_', ' ');
                const number =
                  a.areas
                    .filter((other) => other.template_key === area.template_key)
                    .findIndex((other) => other.id === area.id) + 1;
                const description = `${label} ${number}`;
                const unavailable = !a.expansionEnabled && area.id !== a.livingAreaId;
                return (
                  <li key={area.id} className="flex items-center gap-2">
                    <button
                      className="pixel-btn min-w-0 flex-1 text-left"
                      aria-label={`Enter ${area.name} (${description})`}
                      aria-current={area.id === a.activeAreaId ? 'true' : undefined}
                      disabled={unavailable}
                      onClick={() => {
                        const changed = area.id !== a.activeAreaId;
                        if (selectArea(area.id)) {
                          close();
                          if (changed) playInteractionSound('room.change');
                        }
                      }}
                    >
                      <span className="block truncate">{area.name}</span>
                      <span className="text-xs">{description}</span>
                    </button>
                    <button
                      className="pixel-btn"
                      aria-label={`Rename ${area.name} (${description})`}
                      disabled={!writable || busy}
                      onClick={() => {
                        setName(area.name);
                        setRenaming(area.id);
                        setError(null);
                        setMode('rename');
                      }}
                    >
                      Rename
                    </button>
                  </li>
                );
              })}
            </ul>
            {!a.expansionEnabled && (
              <p className="mt-2 text-sm">More rooms will be available soon.</p>
            )}
            <button
              className="pixel-btn mt-3"
              disabled={
                !writable ||
                !a.expansionEnabled ||
                a.areas.length >= (a.policy?.max_total_rooms ?? 0)
              }
              onClick={() => {
                setName('');
                setQuote(null);
                setError(null);
                setMode('add');
              }}
            >
              Add a room
            </button>
            {a.policy && a.areas.length >= a.policy.max_total_rooms && (
              <p>Your house has reached its room limit.</p>
            )}
          </>
        ) : (
          <div className="space-y-3">
            {mode === 'add' && (
              <label className="block">
                Room template
                <select
                  className="mt-1 block min-h-11 w-full border-2 border-ink bg-white p-2 text-base"
                  value={template}
                  disabled={busy}
                  onChange={(e) => {
                    request.current++;
                    setTemplate(e.target.value);
                    setQuote(null);
                    setError(null);
                  }}
                >
                  {a.templates
                    .filter((t) => a.rules.some((r) => r.template_key === t.key))
                    .map((t) => {
                      const rule = a.rules.find((r) => r.template_key === t.key)!;
                      const count = a.areas.filter((area) => area.template_key === t.key).length;
                      return (
                        <option
                          key={t.key}
                          value={t.key}
                          disabled={!t.purchasable || count >= rule.max_count}
                        >
                          {t.name} · {count} / {rule.max_count}
                        </option>
                      );
                    })}
                </select>
              </label>
            )}
            <label className="block">
              Room name
              <input
                className="mt-1 block min-h-11 w-full border-2 border-ink bg-white p-2 text-base"
                value={name}
                disabled={busy || a.purchaseBusy}
                onChange={(e) => changeName(e.target.value)}
              />
            </label>
            <p className="text-sm">{Array.from(name.trim()).length} / 40 characters</p>
            {mode === 'rename' ? (
              <button
                className="pixel-btn"
                disabled={!writable || busy || !validAreaName(name)}
                onClick={() => void saveName()}
              >
                Save room name
              </button>
            ) : (
              <>
                <button
                  className="pixel-btn"
                  disabled={!writable || busy || !validAreaName(name)}
                  onClick={() => void checkPrice()}
                >
                  Check price
                </button>
                {quote &&
                  (quote.status === 'available' ? (
                    <div className="pixel-panel space-y-2 p-3">
                      <p>
                        “{name.trim()}” · {quote.price} coins
                      </p>
                      <p>Shared wallet: {s.room.coins} coins</p>
                      <button
                        className="pixel-btn"
                        disabled={
                          !writable ||
                          busy ||
                          a.purchaseBusy ||
                          s.room.coins < (quote.price ?? Infinity)
                        }
                        onClick={() => void confirm()}
                      >
                        Buy room for {quote.price} coins
                      </button>
                      {s.room.coins < (quote.price ?? Infinity) && <p>Not enough coins.</p>}
                    </div>
                  ) : (
                    <p role="status">{explainAreaError(quote.status)}</p>
                  ))}
              </>
            )}
          </div>
        )}
      </BottomSheet>
    </>
  );
}
