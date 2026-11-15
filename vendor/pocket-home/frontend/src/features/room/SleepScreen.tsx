import { bus } from '../../game/bus';
import { useAreas } from '../../data/areas';
import { useTogether } from '../../data/together';
import { useFurnitureUi } from './furnitureUi';

/**
 * While I am asleep in a bed (#23) the room dims into a calm "Zzz" screen. It is one big button: tapping anywhere wakes
 * me (the same as Stand up), and leaving the app wakes me too, because the seat is released then. It sits below the
 * action dock, toaster, dialogs and the bottom tabs, so Stand up, a notification or a sheet I need is never hidden
 * behind it. The partner needs nothing from it: they already see my avatar asleep in the room.
 */
export function SleepScreen() {
  const sleeping = useTogether((s) => s.resting?.kind === 'sleep');
  const settled = useFurnitureUi((s) => s.activity?.status === 'posed');
  const together = useTogether((s) => !!s.together);
  if (!sleeping || !settled) return null;
  return (
    <button
      type="button"
      className="sleep-screen"
      aria-label="Wake up"
      onClick={() => bus.emit('furnitureLeave', { epoch: useAreas.getState().viewEpoch })}
    >
      <span className="sleep-zzz" aria-hidden="true">
        💤
      </span>
      <span className="font-pixel text-lg">{together ? 'Sleeping together…' : 'Sleeping…'}</span>
      <span className="text-sm">Tap anywhere to wake up</span>
    </button>
  );
}
