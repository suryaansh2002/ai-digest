import { OPEN_TAB_EVENT } from '../lib/navigation';
import { useAudioLifecycle } from './useAudioLifecycle';
import { useEffect, useRef, useState } from 'react';
import { playInteractionSound } from '../lib/sound';
import { useOnline } from '../lib/online';
import { AuthScreen } from '../features/auth/AuthScreen';
import { PairingScreen } from '../features/pairing/PairingScreen';
import { SettingsScreen } from '../features/settings/SettingsScreen';
import { retryLoad, startSession, useSession } from '../data/session';
import { useLive } from '../data/live';
import { RealtimeBridge } from '../data/RealtimeBridge';
import { RoomView } from '../features/room/RoomView';
import { ShopPanel } from '../features/shop/ShopPanel';
import { PetsPage } from '../features/pets/PetsPage';
import { PetSheet } from '../features/pets/PetSheet';
import { HatchReveal } from '../features/pets/HatchReveal';
import { FeedPage } from '../features/quests/FeedPage';
import { QuestsPage } from '../features/quests/QuestsPage';
import { CoinCounter } from '../ui/CoinCounter';
import { Toaster } from '../ui/Toaster';
import { dateInTz } from '../lib/date';
import { displayStreak } from '../lib/streak';
import { InstallHint } from '../ui/InstallHint';
import { UpdateBanner } from '../ui/UpdateBanner';
import { LoadError } from '../ui/LoadError';
import { cancelAreaStyle, startAreaStyleLifecycle } from '../data/areaStyles';

const TABS = [
  { id: 'room', label: 'Room', icon: '🏠' },
  { id: 'quests', label: 'Quests', icon: '📸' },
  { id: 'feed', label: 'Feed', icon: '💌' },
  { id: 'pets', label: 'Pets', icon: '🐾' },
  { id: 'shop', label: 'Shop', icon: '🛍️' },
] as const;

type TabId = (typeof TABS)[number]['id'];

const asTab = (v: unknown): TabId | null => TABS.find((t) => t.id === v)?.id ?? null;
const tabFromUrl = () => asTab(new URLSearchParams(window.location.search).get('tab'));

export function App() {
  const [tab, setTab] = useState<TabId>(() => tabFromUrl() ?? 'room');
  const [settingsOpen, setSettingsOpen] = useState(false);
  useAudioLifecycle(settingsOpen ? 'settings' : tab);
  const requestedTab = useRef<TabId | null>(null);
  useEffect(() => {
    if (requestedTab.current === tab) {
      requestedTab.current = null;
      playInteractionSound('panel.change');
    }
  }, [tab]);
  const online = useOnline((s) => s.online);
  const fromSnapshot = useSession((s) => s.fromSnapshot);
  const { status, room, authMessage } = useSession();
  useEffect(() => startAreaStyleLifecycle(), []);
  useEffect(() => {
    if (settingsOpen || (tab !== 'room' && tab !== 'shop')) cancelAreaStyle();
  }, [settingsOpen, tab]);
  const partner = useLive((s) => s.partner);
  useEffect(() => startSession(), []);
  useEffect(() => {
    // A tapped notification on an already-open app asks the page to switch tab.
    const onMessage = (e: MessageEvent) => {
      const next = e.data?.type === 'open-tab' ? asTab(e.data.tab) : null;
      if (next) setTab(next);
    };
    navigator.serviceWorker?.addEventListener('message', onMessage);
    // A screen inside the app (for example the locked-photo card in the Feed) asking for another tab.
    const onOpenTab = (e: Event) => {
      const next = asTab((e as CustomEvent<unknown>).detail);
      if (next) setTab(next);
    };
    window.addEventListener(OPEN_TAB_EVENT, onOpenTab);
    return () => {
      navigator.serviceWorker?.removeEventListener('message', onMessage);
      window.removeEventListener(OPEN_TAB_EVENT, onOpenTab);
    };
  }, []);

  if (status === 'loading') {
    return (
      <div className="flex h-full items-center justify-center font-pixel text-xl">Loading...</div>
    );
  }
  if (status === 'error') return <LoadError message={authMessage} onRetry={retryLoad} />;
  if (status === 'signedOut') return <AuthScreen />;
  if (status === 'noRoom') return <PairingScreen />;
  if (settingsOpen) {
    // Keep the live connection (and toasts) running while Settings is open, or your partner sees you vanish.
    return (
      <>
        <SettingsScreen onClose={() => setSettingsOpen(false)} />
        <RealtimeBridge key="realtime" />
        <Toaster />
      </>
    );
  }

  return (
    // The bridge is the second child here and in the Settings layout above, with the same key, so React
    // keeps it mounted when Settings opens. Remounting it rebuilt the live connection and reloaded the
    // house, which left the Rename button disabled for a moment (#66).
    <>
      <div
        className="flex h-full flex-col lg:flex-row-reverse"
        style={{
          paddingTop: 'env(safe-area-inset-top)',
          paddingLeft: 'env(safe-area-inset-left)',
          paddingRight: 'env(safe-area-inset-right)',
        }}
      >
        <main className="relative flex min-h-0 flex-1 flex-col">
          <header className="flex items-center justify-between px-4 py-2 font-pixel">
            <span className="text-lg">{room?.name ?? 'Pocket Home'}</span>
            <span className="flex items-center gap-3 text-sm text-butter">
              <span
                className="flex items-center gap-1 text-mist"
                title={partner ? `${partner.display_name} is online` : 'Partner offline'}
              >
                <span className={`h-3 w-3 ${partner ? 'bg-mint' : 'bg-mist/30'}`} aria-hidden />
                <span className="sr-only">
                  {partner ? `${partner.display_name} is online` : 'Partner is offline'}
                </span>
              </span>
              <CoinCounter
                coins={room?.coins ?? 0}
                streak={
                  room
                    ? displayStreak(
                        room.streak_count,
                        room.last_streak_date,
                        dateInTz(room.timezone),
                      )
                    : 0
                }
              />
              <button
                onClick={() => setSettingsOpen(true)}
                aria-label="Settings"
                className="text-xl"
              >
                ⚙️
              </button>
            </span>
          </header>
          {!online && (
            <p className="bg-blush px-4 py-1 text-center text-sm text-ink" role="status">
              You're offline. {fromSnapshot ? 'Showing your last saved copy. ' : ''}Some things
              won't work until you're back.
            </p>
          )}
          {online && fromSnapshot && (
            <p className="bg-blush px-4 py-1 text-center text-sm text-ink" role="status">
              Showing your saved house. Reconnect and load your house before making changes.
            </p>
          )}
          <div className="min-h-0 flex-1 overflow-y-auto">
            {tab === 'room' || tab === 'shop' ? (
              <div className="relative h-full">
                <div
                  className={
                    tab === 'room' ? 'h-full' : 'pointer-events-none invisible absolute inset-0'
                  }
                  aria-hidden={tab !== 'room'}
                >
                  <RoomView active={tab === 'room'} />
                </div>
                {tab === 'shop' && <ShopPanel />}
              </div>
            ) : tab === 'pets' ? (
              <PetsPage />
            ) : tab === 'quests' ? (
              <QuestsPage />
            ) : tab === 'feed' ? (
              <FeedPage />
            ) : (
              <>
                <h1 className="px-4 font-pixel text-2xl">
                  {TABS.find((t) => t.id === tab)!.label}
                </h1>
                <p className="px-4 pb-2 text-mist/80">Coming soon.</p>
              </>
            )}
          </div>
        </main>

        <nav
          aria-label="Main"
          className="flex justify-around bg-ink lg:w-24 lg:flex-col lg:justify-start lg:gap-2 lg:pt-4"
          style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
        >
          {TABS.map((t) => (
            <button
              key={t.id}
              onClick={() => {
                if (t.id !== tab) requestedTab.current = t.id;
                setTab(t.id);
              }}
              aria-current={tab === t.id ? 'page' : undefined}
              className={`flex flex-1 flex-col items-center justify-center py-2 font-pixel text-xs lg:flex-none ${
                tab === t.id ? 'text-butter' : 'text-mist'
              }`}
            >
              <span className="text-xl" aria-hidden>
                {t.icon}
              </span>
              {t.label}
            </button>
          ))}
        </nav>
        <PetSheet />
        <HatchReveal />
        <Toaster />
        <InstallHint />
        <UpdateBanner />
      </div>
      <RealtimeBridge key="realtime" />
    </>
  );
}
