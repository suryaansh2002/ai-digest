import { useEffect } from 'react';
import { usePets } from '../../data/pets';
import { useAreas } from '../../data/areas';
import { isLoved } from '../../game/pets';
import { useEdit } from '../decorate/editStore';
import { PetIcon } from './PetBits';
import { hidePetActions, openPet, startThrow, stopThrow, usePetUi } from './petUi';

const HIDE_AFTER_MS = 8000;

/**
 * What you can do with the pet you just tapped in the room: play (throw it a ball) or open its details.
 * It goes away by itself, so nothing is left on the screen to dismiss.
 */
export function PetActions() {
  const id = usePetUi((s) => s.actionPetId);
  const throwing = usePetUi((s) => s.throwFor !== null);
  const sheetOpen = usePetUi((s) => s.openPetId !== null);
  const pet = usePets((s) => s.pets.find((p) => p.id === id));
  const editing = useEdit((s) => s.editing);
  const epoch = usePetUi((s) => s.actionViewEpoch);
  const areas = useAreas();
  const here =
    epoch === areas.viewEpoch &&
    (areas.status === 'legacy' ||
      (areas.activeAreaId !== null && areas.activeAreaId === areas.livingAreaId));

  // Hiding the bar must also discard its input mode, so it cannot reappear after editing.
  useEffect(() => {
    if (id && (!here || editing || sheetOpen || !pet)) hidePetActions();
  }, [id, here, editing, sheetOpen, pet]);

  // Restart the countdown whenever something changes (a new pet, throwing starts or stops).
  useEffect(() => {
    if (!id) return;
    const timer = setTimeout(hidePetActions, HIDE_AFTER_MS);
    return () => clearTimeout(timer);
  }, [id, throwing]);

  if (!id || !pet || !here || editing || sheetOpen) return null;
  const loved = isLoved(pet.last_petted_at);
  return (
    <div key={id} className="pet-bar" role="group" aria-label={`${pet.name} actions`}>
      <PetIcon species={pet.species_key} box={32} />
      <div className="min-w-0 flex-1 text-sm">
        <p className="truncate font-pixel">{pet.name}</p>
        <p className="text-xs" role="status">
          {throwing
            ? 'Tap the floor to throw the ball'
            : loved
              ? 'Feeling loved'
              : 'Pat, play or say hello'}
        </p>
      </div>
      <button
        type="button"
        className="pixel-quiet"
        aria-label={throwing ? `Cancel playing with ${pet.name}` : `Play with ${pet.name}`}
        onClick={() => (throwing ? stopThrow() : startThrow(pet.id))}
      >
        {throwing ? 'Cancel' : 'Play'}
      </button>
      <button
        type="button"
        className="pixel-quiet"
        aria-label={`${pet.name} details`}
        onClick={() => {
          hidePetActions();
          openPet(pet.id);
        }}
      >
        Details
      </button>
    </div>
  );
}
