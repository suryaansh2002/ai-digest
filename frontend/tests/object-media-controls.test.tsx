import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';
import { RoomControls } from '../src/features/room/RoomControls';
import { useItems } from '../src/data/items';
import { useSession } from '../src/data/session';
import { bus } from '../src/game/bus';
import { componentHome } from './support/components';
import { makeItem } from './fixtures/data';
import { jsonResponse, mockHttp } from './support/http';
import * as sound from '../src/lib/sound';
const object = (key: string, patch = {}) =>
  makeItem({
    item_key: key,
    rotation: 0,
    placement_version: 0,
    is_on: false,
    media_key: null,
    state_version: 0,
    ...patch,
  });
beforeEach(() => {
  componentHome();
  useSession.setState({ room: { ...useSession.getState().room!, object_contract_version: 1 } });
  useItems.setState({ items: [object('tv')] });
});
it('saves a channel while OFF without powering on or treating a TV as a seat', async () => {
  mockHttp(() => jsonResponse(object('tv', { media_key: 'scenery', state_version: 1 })));
  const user = userEvent.setup();
  render(<RoomControls />);
  await user.click(screen.getByRole('button', { name: 'Interact' }));
  await user.selectOptions(
    screen.getByRole('combobox', { name: 'Channel for Walnut TV' }),
    'scenery',
  );
  expect(await screen.findByRole('button', { name: 'Turn on Walnut TV' })).toBeEnabled();
  await vi.waitFor(() => expect(useItems.getState().items[0].media_key).toBe('scenery'));
  expect(useItems.getState().items[0].is_on).toBe(false);
  expect(screen.queryByRole('button', { name: /Sit.*Walnut/ })).not.toBeInTheDocument();
});
it('shows all three tracks and keeps local listening disabled while OFF', async () => {
  useItems.setState({ items: [object('record_player')] });
  const user = userEvent.setup();
  render(<RoomControls />);
  await user.click(screen.getByRole('button', { name: 'Interact' }));
  expect(within(screen.getByRole('combobox')).getAllByRole('option')).toHaveLength(3);
  expect(screen.getByRole('button', { name: 'Listen here to Calm' })).toBeDisabled();
  expect(screen.getByText('Not listening on this phone')).toBeInTheDocument();
});
it('plays local piano notes and feedback without writing power or moving the avatar', async () => {
  useItems.setState({ items: [object('piano')] });
  const note = vi.spyOn(sound, 'playPianoNote').mockReturnValue(true),
    leave = vi.fn(),
    fx = vi.fn();
  const off = bus.on('furnitureLeave', leave),
    offFx = bus.on('objectNoteFx', fx);
  const user = userEvent.setup();
  render(<RoomControls />);
  await user.click(screen.getByRole('button', { name: 'Interact' }));
  await user.click(screen.getByRole('button', { name: 'Play E on Little upright piano' }));
  expect(note).toHaveBeenCalledWith(1);
  expect(fx).toHaveBeenCalledOnce();
  expect(fetch).not.toHaveBeenCalled();
  expect(leave).not.toHaveBeenCalled();
  act(() => useItems.setState({ items: [] }));
  off();
  offFx();
});
