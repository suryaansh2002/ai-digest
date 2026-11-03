import { useEffect } from 'react';
import { startRealtime } from './realtime';
import { useSession } from './session';

/** Keeps the room channel open while the user is signed in and in a room. Renders nothing. */
export function RealtimeBridge() {
  const roomId = useSession((s) => s.room?.id);
  // Primitive selectors: a refreshed profile object with the same values must not reconnect.
  const id = useSession((s) => s.profile?.id);
  const name = useSession((s) => s.profile?.display_name);
  const character = useSession((s) => s.profile?.character_key);
  const accent = useSession((s) => s.profile?.accent_color);
  const fromSnapshot = useSession((s) => s.fromSnapshot);
  useEffect(() => {
    if (!roomId || !id || !name || !character || !accent || fromSnapshot) return;
    return startRealtime(roomId, {
      user_id: id,
      display_name: name,
      character_key: character,
      accent_color: accent,
    });
  }, [roomId, id, name, character, accent, fromSnapshot]);
  return null;
}
