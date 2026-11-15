import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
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
import { useItems } from '../../data/items';
import { useLive } from '../../data/live';
import { useOnline } from '../../lib/online';
import { livePartnerRoom, roomCards } from './roomCards';
import { RoomCard } from './RoomCard';
import { useRoomCardArtwork } from './useRoomCardArtwork';
import { useRoomDialog } from './useRoomDialog';
import { bus } from '../../game/bus';
import { areaItems } from '../../game/areaItems';
import { isUsableObject } from '../../game/usableObjects';

export function RoomNavigator({
  inline = false,
  enabled = true,
  children,
}: {
  inline?: boolean;
  enabled?: boolean;
  children?: (openRooms: () => void) => ReactNode;
}) {
  const a = useAreas(),
    s = useSession();
  const [openScope, setOpenScope] = useState<string | null>(null);
  const scope = `${s.profile?.id}:${s.room?.id}:${a.scopeId}:${a.viewEpoch}:${enabled}`;
  const available =
    enabled &&
    !!s.room &&
    !!s.profile &&
    a.houseId === s.room.id &&
    a.userId === s.profile.id &&
    a.status !== 'legacy' &&
    a.areas.length > 0;
  // Reset on a new owner/view before children render; a hidden view cannot
  // resurrect this sheet when Room becomes visible again with the same area.
  if (openScope !== null && (openScope !== scope || !available)) setOpenScope(null);
  const close = useCallback(
    () => setOpenScope((current) => (current === scope ? null : current)),
    [scope],
  );
  const open = () => {
    if (available) setOpenScope(scope);
  };
  const active = a.areas.find((area) => area.id === a.activeAreaId);
  return (
    <>
      {children ? (
        children(open)
      ) : a.status === 'legacy' ? (
        <p className="pixel-chip absolute left-3 top-3 z-10 min-h-11 text-xs">
          {s.fromSnapshot
            ? 'Saved living room · read only'
            : 'House update in progress · read only. Reload in a moment.'}
        </p>
      ) : (
        <div className={inline ? '' : 'absolute left-3 top-3 z-10 max-w-[65%]'}>
          <button
            className="pixel-chip min-h-11 truncate"
            aria-label={inline ? 'Change room' : 'Rooms'}
            disabled={!available}
            onClick={() => {
              open();
              playInteractionSound('panel.change');
            }}
          >
            <span aria-hidden>🏠</span>
            <span className="truncate">{inline ? 'Change room' : (active?.name ?? 'Loading')}</span>
            <span aria-hidden>▾</span>
          </button>
        </div>
      )}
      {available && openScope === scope && <RoomList key={scope} onClose={close} />}
    </>
  );
}

function partnerRoomNow() {
  const s = useSession.getState();
  return livePartnerRoom({
    ...s,
    areas: useAreas.getState(),
    ...useLive.getState(),
    online: useOnline.getState().online,
  });
}

function RoomList({ onClose }: { onClose: () => void }) {
  const dialog = useRoomDialog(onClose);
  const a = useAreas(),
    s = useSession(),
    writable = useHouseWritable();
  const [mode, setMode] = useState<'list' | 'add' | 'rename'>('list');
  const [name, setName] = useState('');
  const [template, setTemplate] = useState('bedroom');
  const [renaming, setRenaming] = useState<string | null>(null);
  const [quote, setQuote] = useState<AreaQuote | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const request = useRef(0);
  const items = useItems((state) => state.items);
  useLive();
  useOnline();
  const peer = partnerRoomNow();
  const summaries = useMemo(
    () => roomCards(s.room, a.areas, a.templates, items),
    [s.room, a.areas, a.templates, items],
  );
  const { list, showArtwork } = useRoomCardArtwork(
    mode === 'list',
    a.areas.map((area) => area.id).join(':'),
  );
  useEffect(
    () => () => {
      request.current++;
    },
    [],
  );
  const title = mode === 'list' ? 'Rooms' : mode === 'add' ? 'Add a room' : 'Rename room';
  function close() {
    request.current++;
    onClose();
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
    const id = ++request.current;
    setError(null);
    const result = await purchaseArea(quote, name);
    if (id !== request.current) return;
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
    const id = ++request.current;
    const result = await renameArea(renaming, name);
    if (id !== request.current) return;
    setBusy(false);
    setError(result);
    if (!result) setMode('list');
  }
  async function recover(retry: boolean) {
    setBusy(true);
    const id = ++request.current;
    const result = await (retry ? retryAreaPurchase() : reconcileAreaPurchase());
    if (id !== request.current) return;
    setError(result);
    setBusy(false);
    if (!useAreas.getState().pending) {
      setMode('list');
      setQuote(null);
    }
  }
  const enter = useCallback(
    (id: string) => {
      const changed = id !== useAreas.getState().activeAreaId;
      if (!selectArea(id)) return;
      request.current++;
      onClose();
      if (changed) playInteractionSound('room.change');
    },
    [onClose],
  );
  const rename = useCallback((id: string) => {
    const area = useAreas.getState().areas.find((value) => value.id === id);
    if (!area) return;
    setName(area.name);
    setRenaming(id);
    setError(null);
    setMode('rename');
  }, []);
  const goThere = useCallback(
    (id: string) => {
      if (partnerRoomNow()?.areaId === id) enter(id);
    },
    [enter],
  );
  if (!s.room || !s.profile) return null;
  return (
    <>
      <BottomSheet
        open
        title={title}
        onClose={close}
        containerRef={dialog}
        maxHeight="90%"
        preserveFurniture={mode === 'list'}
      >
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
            {areaItems(items, a.activeAreaId, a.status === 'legacy').some((item) =>
              isUsableObject(item.item_key),
            ) && (
              <button
                className="pixel-quiet mb-3 min-h-11"
                onClick={() => {
                  onClose();
                  bus.emit('objectsOpen', { epoch: a.viewEpoch });
                }}
              >
                Use objects in this room
              </button>
            )}
            <p className="mb-2">
              {a.areas.length} / {a.policy?.max_total_rooms ?? '…'} rooms
            </p>
            <ul ref={list} className="grid gap-3 sm:grid-cols-2" aria-label="House rooms">
              {summaries.map((summary) => (
                <RoomCard
                  key={summary.area.id}
                  summary={summary}
                  current={summary.area.id === a.activeAreaId}
                  unavailable={!a.expansionEnabled && summary.area.id !== a.livingAreaId}
                  renameDisabled={!writable || busy}
                  partnerName={peer?.areaId === summary.area.id ? peer.name : undefined}
                  showArtwork={showArtwork(summary.area.id)}
                  onEnter={enter}
                  onRename={rename}
                  onGoThere={goThere}
                />
              ))}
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
