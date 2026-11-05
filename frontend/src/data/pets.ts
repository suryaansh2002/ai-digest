import { create } from 'zustand';
import { toast } from '../features/decorate/editStore';
import { speciesOf } from '../game/pets';
import { useOnline } from '../lib/online';
import { applyItemChange } from './items';
import { refreshRoom, useSession } from './session';
import { canMutateHouse, houseScope, READ_ONLY_HINT } from './readiness';
import { supabase } from './supabase';

export type Pet = {
  id: string;
  room_id: string;
  species_key: string;
  name: string;
  fullness: number;
  last_fed_at: string;
  /** Last time anyone petted or played with it; null (or absent in an older row) if never. */
  last_petted_at?: string | null;
  created_at: string;
};
export type Egg = {
  id: string;
  room_id: string;
  egg_key: string;
  hatches_at: string;
  hatched: boolean;
  created_at: string;
};

type PetState = { pets: Pet[]; eggs: Egg[]; loaded: boolean };
export const usePets = create<PetState>(() => ({ pets: [], eggs: [], loaded: false }));

function explain(message: string) {
  if (message.includes('not enough coins')) return "You don't have enough coins.";
  if (message.includes('not ready')) return "That egg isn't ready yet.";
  if (message.includes('no pets available')) return 'No pets are available to hatch yet.';
  if (message.includes('already hatched')) return 'That egg has already hatched.';
  if (message.includes('food item not available')) return "That food isn't available.";
  return 'Something went wrong. Please try again.';
}

export async function fetchPets(roomId: string) {
  const scope = houseScope();
  const [p, e] = await Promise.all([
    supabase.from('pets').select('*').eq('room_id', roomId).order('created_at'),
    supabase.from('eggs').select('*').eq('room_id', roomId).order('hatches_at'),
  ]);
  if (!p.error && !e.error && houseScope() === scope && useSession.getState().room?.id === roomId)
    usePets.setState({ pets: p.data as Pet[], eggs: e.data as Egg[], loaded: true });
}

export function onPetChange(
  kind: 'INSERT' | 'UPDATE' | 'DELETE',
  row: Partial<Pet> & { id: string },
) {
  const known = usePets.getState().pets.some((p) => p.id === row.id);
  usePets.setState((s) => {
    if (kind === 'DELETE') return { pets: s.pets.filter((p) => p.id !== row.id) };
    return {
      pets: known
        ? s.pets.map((p) => (p.id === row.id ? { ...p, ...row } : p))
        : [...s.pets, row as Pet],
    };
  });
  // Our own hatch adds the pet first; only the other person's hatch raises this toast.
  if (kind === 'INSERT' && !known)
    toast(`A new pet hatched: ${speciesOf((row as Pet).species_key)?.name ?? 'surprise'}!`);
}

export function onEggChange(
  kind: 'INSERT' | 'UPDATE' | 'DELETE',
  row: Partial<Egg> & { id: string },
) {
  usePets.setState((s) => {
    if (kind === 'DELETE') return { eggs: s.eggs.filter((e) => e.id !== row.id) };
    const known = s.eggs.some((e) => e.id === row.id);
    return {
      eggs: known
        ? s.eggs.map((e) => (e.id === row.id ? { ...e, ...row } : e))
        : [...s.eggs, row as Egg],
    };
  });
}

export async function buyEgg(roomId: string): Promise<string | null> {
  if (!canMutateHouse(roomId)) return READ_ONLY_HINT;
  const scope = houseScope();
  const { data, error } = await supabase.rpc('buy_egg', { p_room: roomId });
  if (error) return explain(error.message);
  if (houseScope() !== scope || useSession.getState().room?.id !== roomId) return READ_ONLY_HINT;
  onEggChange('INSERT', data as Egg);
  void refreshRoom(roomId);
  return null;
}

/** The server picks the species (weighted random). Returns the new pet, or an error message. */
export async function hatchEgg(eggId: string): Promise<{ pet: Pet } | { error: string }> {
  if (!canMutateHouse()) return { error: READ_ONLY_HINT };
  const houseId = useSession.getState().room?.id;
  const scope = houseScope();
  const { data, error } = await supabase.rpc('hatch_egg', { p_egg: eggId });
  if (error) return { error: explain(error.message) };
  if (houseScope() !== scope || useSession.getState().room?.id !== houseId)
    return { error: READ_ONLY_HINT };
  const pet = data as Pet;
  onEggChange('UPDATE', { id: eggId, hatched: true });
  usePets.setState((s) => (s.pets.some((p) => p.id === pet.id) ? s : { pets: [...s.pets, pet] }));
  return { pet };
}

export async function feedPet(petId: string, itemId: string): Promise<string | null> {
  if (!canMutateHouse()) return READ_ONLY_HINT;
  const scope = houseScope();
  const houseId = useSession.getState().room?.id;
  const { data, error } = await supabase.rpc('feed_pet', { p_pet: petId, p_item: itemId });
  if (error) return explain(error.message);
  if (houseScope() !== scope || useSession.getState().room?.id !== houseId) return READ_ONLY_HINT;
  applyItemChange('DELETE', { id: itemId });
  onPetChange('UPDATE', data as Pet);
  return null;
}

export async function renamePet(petId: string, name: string): Promise<boolean> {
  if (!useOnline.getState().online || !canMutateHouse()) return false;
  const clean = name.trim().slice(0, 30);
  const before = usePets.getState().pets.find((p) => p.id === petId);
  if (!before || !clean || clean === before.name) return false;
  const scope = houseScope();
  onPetChange('UPDATE', { id: petId, name: clean });
  const optimistic = usePets.getState().pets.find((p) => p.id === petId);
  const { error } = await supabase.from('pets').update({ name: clean }).eq('id', petId);
  if (houseScope() !== scope) return false;
  if (error) {
    if (usePets.getState().pets.find((p) => p.id === petId) === optimistic)
      onPetChange('UPDATE', { id: petId, name: before.name });
    return false;
  }
  return true;
}

const PET_WRITE_GAP_MS = 8000;
const lastInteraction = new Map<string, number>();

/**
 * Remembers that someone petted or played with a pet, so it looks loved on both phones for a while.
 * Free and best effort: the pat itself is already on screen, so offline or a refusal changes nothing.
 * At most one write per pet every few seconds (the server also rate-limits).
 */
export async function interactWithPet(petId: string, now: number = Date.now()): Promise<void> {
  if (!useOnline.getState().online || !canMutateHouse()) return;
  if (now - (lastInteraction.get(petId) ?? 0) < PET_WRITE_GAP_MS) return;
  lastInteraction.set(petId, now);
  const scope = houseScope();
  const houseId = useSession.getState().room?.id;
  const { data, error } = await supabase.rpc('pet_interact', { p_pet: petId });
  if (error || !data) return;
  if (houseScope() !== scope || useSession.getState().room?.id !== houseId) return;
  onPetChange('UPDATE', data as Pet);
}
