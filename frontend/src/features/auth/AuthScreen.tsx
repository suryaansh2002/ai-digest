import { useState, type FormEvent } from 'react';
import { supabase } from '../../data/supabase';
import { useSession } from '../../data/session';

const inputClass = 'w-full border-2 border-ink bg-white p-2 text-ink';

export function AuthScreen() {
  const [mode, setMode] = useState<'in' | 'up'>('in');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const authMessage = useSession((s) => s.authMessage);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const email = String(f.get('email')).trim();
    const password = String(f.get('password'));
    setBusy(true);
    setError(null);
    setInfo(null);
    if (mode === 'in') {
      const { error } = await supabase.auth.signInWithPassword({ email, password });
      if (error) setError(error.message);
    } else {
      const { data, error } = await supabase.auth.signUp({
        email,
        password,
        options: { data: { display_name: String(f.get('name')).trim() } },
      });
      if (error) setError(error.message);
      else if (!data.session)
        setInfo('Account created. Check your email to confirm, then sign in.');
    }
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
      <form onSubmit={submit} className="pixel-panel w-full max-w-sm space-y-3 p-5">
        <h1 className="font-pixel text-2xl">Pocket Home</h1>
        <p className="text-sm">A tiny home for two, in your pocket.</p>
        {authMessage && (
          <p className="text-sm text-berry-strong" role="alert">
            {authMessage}
          </p>
        )}
        {mode === 'up' && (
          <label className="block text-sm">
            Your name
            <input
              name="name"
              required
              maxLength={40}
              autoComplete="nickname"
              className={inputClass}
            />
          </label>
        )}
        <label className="block text-sm">
          Email
          <input name="email" type="email" required autoComplete="email" className={inputClass} />
        </label>
        <label className="block text-sm">
          Password
          <input
            name="password"
            type="password"
            required
            minLength={6}
            autoComplete={mode === 'in' ? 'current-password' : 'new-password'}
            className={inputClass}
          />
        </label>
        {error && (
          <p className="text-sm text-berry-strong" role="alert">
            {error}
          </p>
        )}
        {info && (
          <p className="text-sm" role="status">
            {info}
          </p>
        )}
        <button className="pixel-btn w-full" type="submit" disabled={busy}>
          {mode === 'in' ? 'Sign in' : 'Create account'}
        </button>
        <button
          type="button"
          className="w-full text-sm underline"
          onClick={() => {
            setMode(mode === 'in' ? 'up' : 'in');
            setError(null);
          }}
        >
          {mode === 'in' ? 'New here? Create an account' : 'Have an account? Sign in'}
        </button>
      </form>
    </div>
  );
}
