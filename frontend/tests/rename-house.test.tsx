import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { RenameHouse } from '../src/features/settings/RenameHouse';
import { useSession } from '../src/data/session';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

let home: ReturnType<typeof componentHome>;
beforeEach(() => {
  home = componentHome();
});
const field = () => screen.getByLabelText('House name') as HTMLInputElement;

describe('the house name in Settings', () => {
  it('shows the name with a Rename button', () => {
    render(<RenameHouse />);
    expect(screen.getByRole('heading', { name: home.room.name })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Rename' })).toBeEnabled();
  });

  it('opens a field with the current name, at least 16px so iPhone does not zoom', async () => {
    const user = userEvent.setup();
    render(<RenameHouse />);
    await user.click(screen.getByRole('button', { name: 'Rename' }));
    expect(field()).toHaveValue(home.room.name);
    expect(field().className).toContain('text-base');
    expect(field()).toHaveAttribute('maxlength', '40');
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled(); // nothing changed yet
  });

  it('saves a new name for both of you', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => jsonResponse({ ...home.room, name: 'Our Place' }));
    render(<RenameHouse />);
    await user.click(screen.getByRole('button', { name: 'Rename' }));
    await user.clear(field());
    await user.type(field(), '  Our Place  ');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(calls[0].body).toEqual({ name: 'Our Place' });
    expect(await screen.findByRole('heading', { name: 'Our Place' })).toBeInTheDocument();
    expect(useSession.getState().room?.name).toBe('Our Place');
  });

  it('saves with Enter and cancels with Escape', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => jsonResponse({ ...home.room, name: 'Enter Home' }));
    render(<RenameHouse />);
    await user.click(screen.getByRole('button', { name: 'Rename' }));
    await user.clear(field());
    await user.type(field(), 'Enter Home{Enter}');
    expect(calls).toHaveLength(1);
    await screen.findByRole('heading', { name: 'Enter Home' });
    await user.click(screen.getByRole('button', { name: 'Rename' }));
    await user.type(field(), '{Escape}');
    expect(screen.getByRole('heading', { name: 'Enter Home' })).toBeInTheDocument();
    expect(calls).toHaveLength(1);
  });

  it('will not save a blank, unchanged or too long name', async () => {
    const user = userEvent.setup();
    render(<RenameHouse />);
    await user.click(screen.getByRole('button', { name: 'Rename' }));
    await user.clear(field());
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    await user.type(field(), '   ');
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    expect(screen.getByText('Use a name of 1 to 40 characters.')).toBeInTheDocument();
    await user.clear(field());
    await user.type(field(), `${home.room.name}  `); // same name with spaces: unchanged
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
  });

  it('shows saving, and ignores a second tap while it works', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    const calls = mockHttp(() => pending.promise);
    render(<RenameHouse />);
    await user.click(screen.getByRole('button', { name: 'Rename' }));
    await user.type(field(), '2');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(screen.getByRole('button', { name: 'Saving...' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeDisabled();
    await user.keyboard('{Enter}');
    expect(calls).toHaveLength(1);
    await act(async () =>
      pending.resolve(jsonResponse({ ...home.room, name: `${home.room.name}2` })),
    );
  });

  it('keeps what you typed and says why when it fails', async () => {
    const user = userEvent.setup();
    mockHttp(() => apiError('nope', 500));
    render(<RenameHouse />);
    await user.click(screen.getByRole('button', { name: 'Rename' }));
    await user.type(field(), ' again');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't rename the house");
    expect(field()).toHaveValue(`${home.room.name} again`);
    expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled(); // try again
  });

  it('cannot start renaming offline, and can again after reconnecting', () => {
    useOnline.setState({ online: false });
    render(<RenameHouse />);
    expect(screen.getByRole('button', { name: 'Rename' })).toBeDisabled();
    act(() => useOnline.setState({ online: true }));
    expect(screen.getByRole('button', { name: 'Rename' })).toBeEnabled();
  });
});
