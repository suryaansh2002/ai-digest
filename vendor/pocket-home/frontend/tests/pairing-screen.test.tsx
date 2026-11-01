import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { PairingScreen } from '../src/features/pairing/PairingScreen';
import { componentHome } from './support/components';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

let home: ReturnType<typeof componentHome>;
beforeEach(() => {
  home = componentHome();
});

describe('room pairing forms', () => {
  it('greets the signed-in person and creates a named room in the configured timezone', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => jsonResponse(home.room));
    render(<PairingScreen />);
    expect(screen.getByRole('heading', { name: 'Hi Ada' })).toBeInTheDocument();
    await user.clear(screen.getByLabelText('Room name'));
    await user.type(screen.getByLabelText('Room name'), 'Our place');
    await user.click(screen.getByRole('button', { name: 'Create our room' }));
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatchObject({
      method: 'POST',
      body: { p_name: 'Our place', p_timezone: 'Asia/Singapore' },
    });
    expect(calls[0].url.pathname).toBe('/rest/v1/rpc/create_room');
    expect(home.refresh).toHaveBeenCalledOnce();
  });

  it('requires a code and limits typed input to six characters', async () => {
    const user = userEvent.setup();
    render(<PairingScreen />);
    await user.click(screen.getByRole('button', { name: 'Join room' }));
    expect(fetch).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText('Invite code'), 'ABC123EXTRA');
    expect(screen.getByLabelText('Invite code')).toHaveValue('ABC123');
  });

  it('joins with the entered invite code and refreshes membership', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => jsonResponse(home.room));
    render(<PairingScreen />);
    await user.type(screen.getByLabelText('Invite code'), 'abc123');
    await user.click(screen.getByRole('button', { name: 'Join room' }));
    expect(calls[0].url.pathname).toBe('/rest/v1/rpc/join_room');
    expect(calls[0].body).toEqual({ p_code: 'abc123' });
    expect(home.refresh).toHaveBeenCalledOnce();
  });

  it.each([
    ['invalid invite code', "That code doesn't match any room. Check it and try again."],
    ['room is full', 'That room already has two people.'],
    ['already in a room', "You're already in a room."],
    ['temporary failure', 'temporary failure'],
  ])('explains %s without refreshing membership', async (message, expected) => {
    const user = userEvent.setup();
    mockHttp(() => apiError(message, 400));
    render(<PairingScreen />);
    await user.type(screen.getByLabelText('Invite code'), 'ABC123');
    await user.click(screen.getByRole('button', { name: 'Join room' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(expected);
    expect(home.refresh).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Join room' })).toBeEnabled();
  });

  it('prevents competing create/join submissions and permits retry after failure', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    const calls = mockHttp(() => pending.promise);
    render(<PairingScreen />);
    await user.click(screen.getByRole('button', { name: 'Create our room' }));
    expect(screen.getByRole('button', { name: 'Create our room' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Join room' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Create our room' }));
    expect(calls).toHaveLength(1);
    await act(async () => pending.resolve(apiError('temporary failure', 400)));
    expect(screen.getByRole('alert')).toHaveTextContent('temporary failure');
    mockHttp(() => jsonResponse(home.room));
    await user.click(screen.getByRole('button', { name: 'Create our room' }));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(home.refresh).toHaveBeenCalledOnce();
  });

  it('lets the person sign out from pairing', async () => {
    const user = userEvent.setup();
    render(<PairingScreen />);
    await user.click(screen.getByRole('button', { name: 'Sign out' }));
    expect(home.signOut).toHaveBeenCalledOnce();
  });
});
