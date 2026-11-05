import { vi } from 'vitest';
import * as feedback from '../../src/features/decorate/editStore';
import { useSession } from '../../src/data/session';
import { supabase } from '../../src/data/supabase';
import * as sound from '../../src/lib/sound';
import { useOnline } from '../../src/lib/online';
import { makeProfile, makeRoom } from '../fixtures/room';
import { seedAreas } from '../fixtures/areas';

/** Real stores and a fixed date; replace only external/session and feedback effects. */
export function componentHome() {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-10-31T12:00:00Z'));
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: null }, error: null });
  vi.spyOn(sound, 'playSound').mockImplementation(() => undefined);
  vi.spyOn(sound, 'playInteractionSound').mockReturnValue(true);
  // Toast lifetime is tested separately; other components assert notification requests.
  vi.spyOn(feedback, 'toast').mockImplementation(() => undefined);
  const profile = makeProfile();
  const partner = makeProfile({
    id: '00000000-0000-4000-8000-000000000003',
    display_name: 'Ben',
  });
  const room = makeRoom({ timezone: 'UTC' });
  const refresh = vi.fn<() => Promise<void>>().mockResolvedValue(undefined);
  const signOut = vi.fn<() => Promise<void>>().mockResolvedValue(undefined);
  useSession.setState({
    status: 'ready',
    profile,
    room,
    members: [profile, partner],
    refresh,
    signOut,
  });
  useOnline.setState({ online: true });
  seedAreas();
  return { profile, partner, room, refresh, signOut };
}
