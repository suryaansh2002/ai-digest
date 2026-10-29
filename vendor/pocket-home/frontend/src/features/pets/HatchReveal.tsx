import { usePets } from '../../data/pets';
import { speciesOf } from '../../game/pets';
import { PetIcon, RarityBadge } from './PetBits';
import { usePetUi } from './petUi';

/** Shown right after an egg hatches: who's inside, and how rare. */
export function HatchReveal() {
  const id = usePetUi((s) => s.hatched);
  const pet = usePets((s) => s.pets.find((p) => p.id === id));
  if (!pet) return null;
  const sp = speciesOf(pet.species_key);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-dusk/90 p-6" role="dialog" aria-modal="true" aria-label="New pet">
      <div className="pixel-panel hatch-pop flex w-full max-w-xs flex-col items-center gap-3 p-6 text-center">
        <p className="font-pixel text-lg">It hatched!</p>
        <div className="hatch-bounce"><PetIcon species={pet.species_key} box={128} /></div>
        <p className="font-pixel text-2xl">{sp?.name ?? pet.name}</p>
        {sp && <RarityBadge rarity={sp.rarity} />}
        <button className="pixel-btn w-full" onClick={() => usePetUi.setState({ hatched: null })}>Great</button>
      </div>
    </div>
  );
}
