import { create } from 'zustand';

/** Which pet's detail sheet is open (set by tapping a pet in the room or in the Pets tab). */
export const usePetUi = create<{ openPetId: string | null; hatched: string | null }>(() => ({ openPetId: null, hatched: null }));
export const openPet = (id: string | null) => usePetUi.setState({ openPetId: id });
