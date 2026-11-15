import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';
import { RoomControls } from '../src/features/room/RoomControls';
import { useItems } from '../src/data/items';
import { useSession } from '../src/data/session';
import { useAreas } from '../src/data/areas';
import { useOnline } from '../src/lib/online';
import { useFurnitureUi } from '../src/features/room/furnitureUi';
import { bus } from '../src/game/bus';
import { componentHome } from './support/components';
import { makeItem } from './fixtures/data';
import { deferred, jsonResponse, mockHttp } from './support/http';
import * as sound from '../src/lib/sound';

const lamp = (patch = {}) =>
  makeItem({
    item_key: 'lamp_cream',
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
  useItems.setState({ items: [lamp()], loaded: true });
});

it('offers Interact without adding a sixth dock entry and confirms before sound/state', async () => {
  const user = userEvent.setup(),
    response = deferred<Response>();
  mockHttp(() => response.promise);
  render(<RoomControls partnerName="Ben" onRooms={() => {}} />);
  expect(within(screen.getByRole('toolbar')).getAllByRole('button')).toHaveLength(5);
  await user.click(screen.getByRole('button', { name: 'Interact' }));
  expect(screen.getByRole('dialog', { name: 'Interact' })).toHaveAttribute(
    'data-preserve-furniture',
  );
  await user.click(screen.getByRole('button', { name: 'Turn on Cream lamp' }));
  expect(screen.getByRole('button', { name: 'Saving Cream lamp' })).toBeDisabled();
  expect(screen.getByText('Saving…', { selector: 'p' })).toBeInTheDocument();
  expect(sound.playInteractionSound).not.toHaveBeenCalledWith('object.switch', expect.anything());
  await act(async () => response.resolve(jsonResponse(lamp({ is_on: true, state_version: 1 }))));
  expect(await screen.findByRole('button', { name: 'Turn off Cream lamp' })).toBeEnabled();
  expect(sound.playInteractionSound).toHaveBeenCalledWith('object.switch', expect.anything());
});

it.each(['offline', 'saved copy', 'old server'])(
  'shows confirmed state but disables %s writes with a reason',
  async (mode) => {
    if (mode === 'offline') useOnline.setState({ online: false });
    if (mode === 'saved copy') useSession.setState({ fromSnapshot: true });
    if (mode === 'old server')
      useSession.setState({
        room: { ...useSession.getState().room!, object_contract_version: undefined },
      });
    const user = userEvent.setup();
    render(<RoomControls />);
    await user.click(screen.getByRole('button', { name: 'Interact' }));
    expect(screen.getByRole('button', { name: 'Turn on Cream lamp' })).toBeDisabled();
    expect(screen.getByRole('dialog').querySelector('[role="status"]')).not.toBeNull();
    expect(fetch).not.toHaveBeenCalled();
  },
);

it('keeps unknown legacy state distinct from OFF', async () => {
  useItems.setState({ items: [makeItem({ item_key: 'lamp_cream' })] });
  const user = userEvent.setup();
  render(<RoomControls />);
  await user.click(screen.getByRole('button', { name: 'Interact' }));
  expect(screen.getByText('State unavailable')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Turn on Cream lamp' })).toBeDisabled();
});

it('routes a canvas switch without issuing a furniture-leave request', async () => {
  const leave = vi.fn(),
    off = bus.on('furnitureLeave', leave);
  mockHttp(() => jsonResponse(lamp({ is_on: true, state_version: 1 })));
  const epoch = useAreas.getState().viewEpoch;
  useFurnitureUi.setState({
    activity: { key: 'pose', epoch, item: 'sofa', name: 'Sofa', status: 'posed' },
  });
  render(<RoomControls />);
  act(() => bus.emit('objectToggle', { item: lamp().id, epoch }));
  await vi.waitFor(() => expect(useItems.getState().items[0].is_on).toBe(true));
  expect(leave).not.toHaveBeenCalled();
  expect(screen.getByRole('button', { name: 'Stand up' })).toBeInTheDocument();
  off();
});

it('provides a focused object sheet while the dock retains Stand up', async () => {
  const user = userEvent.setup(),
    epoch = useAreas.getState().viewEpoch;
  useFurnitureUi.setState({
    activity: { key: 'pose', epoch, item: 'sofa', name: 'Sofa', status: 'posed' },
  });
  render(<RoomControls />);
  act(() => bus.emit('objectsOpen', { epoch }));
  const dialog = screen.getByRole('dialog', { name: 'Objects in this room' });
  expect(dialog).toHaveAttribute('data-preserve-furniture');
  expect(dialog.contains(document.activeElement)).toBe(true);
  expect(within(dialog).getByRole('button', { name: 'Stand up' })).toBeInTheDocument();
  await user.keyboard('{Escape}');
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

it('closes the chooser and ignores old canvas actions after the view changes', async () => {
  const user = userEvent.setup();
  render(<RoomControls />);
  const epoch = useAreas.getState().viewEpoch;
  await user.click(screen.getByRole('button', { name: 'Interact' }));
  act(() => useAreas.setState({ viewEpoch: 'another-visit' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  act(() => bus.emit('objectToggle', { item: lamp().id, epoch }));
  expect(fetch).not.toHaveBeenCalled();
});
