import { create } from 'zustand';
import { usePets } from '../../data/pets';
import { playInteractionSound } from '../../lib/sound';
import { petClip } from '../../lib/audioClips';

/**
 * Pet UI state. `openPetId` is the detail sheet (opened from the Pets tab or the action bar). `actionPetId`
 * is the pet you just tapped in the room: its small action bar is showing. `throwFor` is set while you are
 * about to throw it a ball (your next tap on the floor is the throw).
 */
export const usePetUi = create<{
  openPetId: string | null;
  hatched: string | null;
  actionPetId: string | null;
  throwFor: string | null;
  /** The scene view in which this local interaction started. */
  actionViewEpoch: string | null;
}>(() => ({
  openPetId: null,
  hatched: null,
  actionPetId: null,
  throwFor: null,
  actionViewEpoch: null,
}));
export const openPet = (id: string | null) => {
  if (id) hidePetActions();
  const pet = usePets.getState().pets.find((p) => p.id === id);
  if (pet && usePetUi.getState().openPetId !== id)
    playInteractionSound('pet.open', { clip: petClip(pet.species_key) });
  usePetUi.setState({ openPetId: id });
};
export const showPetActions = (id: string, viewEpoch: string) =>
  usePetUi.setState({ actionPetId: id, throwFor: null, actionViewEpoch: viewEpoch });
export const startThrow = (id: string) => {
  const ui = usePetUi.getState();
  if (ui.actionPetId === id && ui.actionViewEpoch !== null && !ui.openPetId)
    usePetUi.setState({ throwFor: id });
};
export const stopThrow = () => usePetUi.setState({ throwFor: null });
export const hidePetActions = () =>
  usePetUi.setState({ actionPetId: null, throwFor: null, actionViewEpoch: null });
