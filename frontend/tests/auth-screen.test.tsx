import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { AuthApiError } from '@supabase/supabase-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthScreen } from '../src/features/auth/AuthScreen';
import { supabase } from '../src/data/supabase';
import { useSession } from '../src/data/session';
import { makeAuthSession } from './fixtures/auth';
import { deferred } from './support/http';

beforeEach(() => {
  const session = makeAuthSession();
  vi.spyOn(supabase.auth, 'signInWithPassword').mockResolvedValue({
    data: { session, user: session.user },
    error: null,
  });
  vi.spyOn(supabase.auth, 'signUp').mockResolvedValue({
    data: { session: null, user: session.user },
    error: null,
  });
});

async function credentials() {
  const user = userEvent.setup();
  render(<AuthScreen />);
  await user.type(screen.getByLabelText('Email'), 'ada@example.test');
  await user.type(screen.getByLabelText('Password'), 'Secret123!');
  return user;
}

describe('authentication form', () => {
  it.each(['empty', 'invalid email'])(
    'native validation blocks %s credentials',
    async (scenario) => {
      const user = userEvent.setup();
      render(<AuthScreen />);
      if (scenario !== 'empty') {
        await user.type(screen.getByLabelText('Email'), 'not-an-email');
        await user.type(screen.getByLabelText('Password'), 'Secret123!');
      }
      await user.click(screen.getByRole('button', { name: 'Sign in' }));
      expect(supabase.auth.signInWithPassword).not.toHaveBeenCalled();
    },
  );

  it('declares the browser password length constraint', () => {
    render(<AuthScreen />);
    // jsdom does not implement interactive minlength validation; browser checks follow in Phase 5.
    expect(screen.getByLabelText('Password')).toHaveAttribute('minlength', '6');
  });

  it('submits credentials by keyboard and leaves password whitespace intact', async () => {
    const user = await credentials();
    await user.clear(screen.getByLabelText('Password'));
    await user.type(screen.getByLabelText('Password'), ' Secret123! ');
    await user.keyboard('{Enter}');
    expect(supabase.auth.signInWithPassword).toHaveBeenCalledExactlyOnceWith({
      email: 'ada@example.test',
      password: ' Secret123! ',
    });
  });

  it('disables duplicate sign-in submissions until the request settles', async () => {
    const pending = deferred<Awaited<ReturnType<typeof supabase.auth.signInWithPassword>>>();
    vi.mocked(supabase.auth.signInWithPassword).mockReturnValue(pending.promise);
    const user = await credentials();
    const submit = screen.getByRole('button', { name: 'Sign in' });
    await user.click(submit);
    expect(submit).toBeDisabled();
    await user.click(submit);
    expect(supabase.auth.signInWithPassword).toHaveBeenCalledTimes(1);
    await act(async () =>
      pending.resolve({
        data: { session: null, user: null },
        error: new AuthApiError('Invalid login credentials', 400, 'invalid_credentials'),
      }),
    );
    expect(screen.getByRole('alert')).toHaveTextContent('Invalid login credentials');
    expect(submit).toBeEnabled();
  });

  it('shows session errors and clears a login failure when changing form mode', async () => {
    useSession.setState({ authMessage: 'Your session expired. Sign in again.' });
    vi.mocked(supabase.auth.signInWithPassword).mockResolvedValue({
      data: { user: null, session: null },
      error: new AuthApiError('Wrong password', 400, 'invalid_credentials'),
    });
    const user = await credentials();
    expect(screen.getByRole('alert')).toHaveTextContent('Your session expired');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(screen.getAllByRole('alert').map((element) => element.textContent)).toContain(
      'Wrong password',
    );
    await user.click(screen.getByRole('button', { name: 'New here? Create an account' }));
    expect(screen.queryByText('Wrong password')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Your name')).toBeRequired();
    expect(screen.getByLabelText('Password')).toHaveAttribute('autocomplete', 'new-password');
  });

  it('requires a name, submits a trimmed name and explains email confirmation', async () => {
    const user = await credentials();
    await user.click(screen.getByRole('button', { name: 'New here? Create an account' }));
    await user.click(screen.getByRole('button', { name: 'Create account' }));
    expect(supabase.auth.signUp).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText('Your name'), '  Ada  ');
    await user.click(screen.getByRole('button', { name: 'Create account' }));
    expect(supabase.auth.signUp).toHaveBeenCalledExactlyOnceWith({
      email: 'ada@example.test',
      password: 'Secret123!',
      options: { data: { display_name: 'Ada' } },
    });
    expect(screen.getByRole('status')).toHaveTextContent('Check your email to confirm');
  });

  it('does not request confirmation when signup already creates a session', async () => {
    const session = makeAuthSession();
    vi.mocked(supabase.auth.signUp).mockResolvedValue({
      data: { session, user: session.user },
      error: null,
    });
    const user = await credentials();
    await user.click(screen.getByRole('button', { name: 'New here? Create an account' }));
    await user.type(screen.getByLabelText('Your name'), 'Ada');
    await user.click(screen.getByRole('button', { name: 'Create account' }));
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('shows signup failures and allows a corrected retry', async () => {
    vi.mocked(supabase.auth.signUp).mockResolvedValueOnce({
      data: { session: null, user: null },
      error: new AuthApiError('Email already registered', 422, 'email_exists'),
    });
    const user = await credentials();
    await user.click(screen.getByRole('button', { name: 'New here? Create an account' }));
    await user.type(screen.getByLabelText('Your name'), 'Ada');
    const submit = screen.getByRole('button', { name: 'Create account' });
    await user.click(submit);
    expect(screen.getByRole('alert')).toHaveTextContent('Email already registered');
    await user.click(submit);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Account created');
  });
});
