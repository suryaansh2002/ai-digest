import { useState, type FormEvent } from 'react';
import { supabase } from '../../data/supabase';
import { useSession } from '../../data/session';
import { env } from '../../lib/env';

const inputClass = 'w-full border-2 border-ink bg-white p-2 text-ink';

/** Friendly text for the errors our RPCs raise. */
function explain(message: string) {
  if (message.includes('invalid invite code'))
    return "That code doesn't match any room. Check it and try again.";
  if (message.includes('room is full')) return 'That room already has two people.';
  if (message.includes('already in a room')) return "You're already in a room.";
  return message;
}

export function PairingScreen() {
  const { profile, refresh, signOut } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const name = String(new FormData(e.currentTarget).get('name') ?? '');
    const { error } = await supabase.rpc('create_room', {
      p_name: name,
      p_timezone: env.roomTimezone,
    });
    if (error) setError(explain(error.message));
    else await refresh();
    setBusy(false);
  }

  async function join(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const code = String(new FormData(e.currentTarget).get('code') ?? '');
    const { error } = await supabase.rpc('join_room', { p_code: code });
    if (error) setError(explain(error.message));
    else await refresh();
    setBusy(false);
  }

  return (
    <div
      className="flex h-full items-center justify-center overflow-y-auto p-4"
      style={{
        paddingTop: 'calc(env(safe-area-inset-top) + 16px)',
        paddingBottom: 'calc(env(safe-area-inset-bottom) + 16px)',
      }}
    >
      <div className="w-full max-w-sm space-y-4">
        <h1 className="font-pixel text-2xl">Hi {profile?.display_name ?? ''}</h1>
        <form onSubmit={create} className="pixel-panel space-y-3 p-5">
          <h2 className="font-pixel text-lg">Create our room</h2>
          <label className="block text-sm">
            Room name
            <input name="name" defaultValue="Our Nook" maxLength={40} className={inputClass} />
          </label>
          <button className="pixel-btn w-full" disabled={busy}>
            Create our room
          </button>
        </form>
        <form onSubmit={join} className="pixel-panel space-y-3 p-5">
          <h2 className="font-pixel text-lg">Join with a code</h2>
          <label className="block text-sm">
            Invite code
            <input
              name="code"
              required
              maxLength={6}
              autoCapitalize="characters"
              autoComplete="off"
              className={`${inputClass} uppercase tracking-widest`}
            />
          </label>
          <button className="pixel-btn w-full" disabled={busy}>
            Join room
          </button>
        </form>
        {error && (
          <p className="text-sm text-blush" role="alert">
            {error}
          </p>
        )}
        <button className="w-full text-sm underline" onClick={() => void signOut()}>
          Sign out
        </button>
      </div>
    </div>
  );
}
