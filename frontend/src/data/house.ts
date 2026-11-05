import { toast } from '../features/decorate/editStore';
import { validAreaName } from './areaPurchases';
import { canMutateHouse, houseScope, READ_ONLY_HINT } from './readiness';
import { useSession } from './session';
import { supabase } from './supabase';
import type { Room } from './types';
import { acceptFurnitureRoom } from './furnitureContract';

export const HOUSE_NAME_MAX = 40;
export const NAME_HINT = `Use a name of 1 to ${HOUSE_NAME_MAX} characters.`;

/** The house name follows the same rule as the room names inside it. */
export const validHouseName = (name: string) => validAreaName(name);

/** Renames the house for both of you. Returns an error message, or null when it worked. */
export async function renameHouse(roomId: string, rawName: string): Promise<string | null> {
  const name = rawName.trim();
  if (!validHouseName(name)) return NAME_HINT;
  if (!canMutateHouse(roomId)) return READ_ONLY_HINT;
  const scope = houseScope();
  const { data, error } = await supabase
    .from('rooms')
    .update({ name })
    .eq('id', roomId)
    .select()
    .single();
  if (error || !data) return "Couldn't rename the house. Check your connection and try again.";
  // Your partner's screen gets the same change through the live room update.
  if (
    scope === houseScope() &&
    useSession.getState().room?.id === roomId &&
    acceptFurnitureRoom(data as Room, useSession.getState().room)
  )
    useSession.setState({ room: data as Room });
  toast(`Your house is now called ${name}.`);
  return null;
}
