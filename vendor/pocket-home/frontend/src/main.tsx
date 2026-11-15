import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './app/App';
import { ErrorBoundary } from './ui/ErrorBoundary';
import './styles/index.css';
import { useItems } from './data/items';
import { useSession } from './data/session';
import { useQuests } from './data/quests';
import { usePets } from './data/pets';
import { supabase } from './data/supabase';
import { useAreas } from './data/areas';
import { useTogether } from './data/together';
import { audioStats } from './lib/sound';
import { busListenerCounts } from './game/bus';

// Dev-only handles so end-to-end tests can read app state.
if (import.meta.env.DEV)
  (window as unknown as Record<string, unknown>).__pocket = {
    items: useItems,
    session: useSession,
    quests: useQuests,
    pets: usePets,
    areas: useAreas,
    together: useTogether,
    supabase,
    diagnostics: { audio: audioStats, bus: busListenerCounts },
  };

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </StrictMode>,
);
