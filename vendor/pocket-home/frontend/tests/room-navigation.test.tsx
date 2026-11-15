import { act, render, screen, within } from '@testing-library/react';
import { StrictMode } from 'react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';
import { RoomNavigator } from '../src/features/room/RoomNavigator';
import { RoomControls } from '../src/features/room/RoomControls';
import { useAreas } from '../src/data/areas';
import { useSession } from '../src/data/session';
import { useLive } from '../src/data/live';
import { useOnline } from '../src/lib/online';
import { useItems } from '../src/data/items';
import { componentHome } from './support/components';
import { seedModernStyles } from './fixtures/styles';
import { makeItem } from './fixtures/data';
import { chooseAreaStyle, startAreaStyleLifecycle, useAreaStyles } from '../src/data/areaStyles';
import { deferred, jsonResponse, mockHttp } from './support/http';
import { playInteractionSound } from '../src/lib/sound';

let home: ReturnType<typeof componentHome>, fixture: ReturnType<typeof seedModernStyles>;
beforeEach(() => {
  home = componentHome();
  fixture = seedModernStyles();
  useLive.setState({
    connection: 'connected',
    partner: {
      user_id: home.partner.id,
      display_name: home.partner.display_name,
      character_key: home.partner.character_key,
      accent_color: home.partner.accent_color,
      area_id: fixture.areas[1].id,
      view_epoch: 'partner-visit',
    },
  });
});

it('summarizes saved rooms with one current marker and no extra game', async () => {
  const user = userEvent.setup();
  useItems.setState({ items: [makeItem(), makeItem({ id: 'stored', is_placed: false })] });
  const { container } = render(<RoomNavigator />);
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  expect(screen.getAllByText('You are here')).toHaveLength(1);
  expect(screen.getByRole('button', { name: 'Enter Living room (Living room 1)' })).toHaveAttribute(
    'aria-current',
    'true',
  );
  expect(screen.getByRole('listitem', { name: 'Living room (Living room 1)' })).toHaveTextContent(
    '1 item',
  );
  expect(container.querySelectorAll('canvas')).toHaveLength(0);
});

it('Go there changes only the local selected room and plays one room cue', async () => {
  const user = userEvent.setup();
  render(<RoomNavigator />);
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  expect(screen.getByText("Ben's selected room")).toBeInTheDocument();
  const peer = useLive.getState().partner;
  await user.click(screen.getByRole('button', { name: 'Go there' }));
  expect(useAreas.getState().activeAreaId).toBe(fixture.areas[1].id);
  expect(useSession.getState().room).toEqual(fixture.room);
  expect(useLive.getState().partner).toBe(peer);
  expect(
    vi.mocked(playInteractionSound).mock.calls.filter(([cue]) => cue === 'room.change'),
  ).toHaveLength(1);
  expect(fetch).not.toHaveBeenCalled();
});

it.each([
  'offline',
  'reconnecting',
  'snapshot',
  'unknown room',
  'old client',
  'outsider',
  'incomplete house',
])('hides the partner badge for %s data', async (reason) => {
  if (reason === 'offline') useOnline.setState({ online: false });
  if (reason === 'reconnecting') useLive.setState({ connection: 'reconnecting' });
  if (reason === 'snapshot') useSession.setState({ fromSnapshot: true });
  if (reason === 'unknown room')
    useLive.setState({ partner: { ...useLive.getState().partner!, area_id: 'other-house' } });
  if (reason === 'old client')
    useLive.setState({ partner: { ...useLive.getState().partner!, area_id: undefined } });
  if (reason === 'outsider')
    useLive.setState({ partner: { ...useLive.getState().partner!, user_id: 'outsider' } });
  if (reason === 'incomplete house') useAreas.setState({ complete: false });
  const user = userEvent.setup();
  render(<RoomNavigator />);
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  expect(screen.queryByText(/selected room/)).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Go there' })).not.toBeInTheDocument();
});

it('keeps a private draft when opening/dismissing Rooms and drops it on an actual switch', async () => {
  const stop = startAreaStyleLifecycle(),
    user = userEvent.setup();
  chooseAreaStyle({ wall_key: 'wall_mint' });
  render(<RoomNavigator />);
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  await user.click(
    within(screen.getByRole('dialog')).getAllByRole('button', { name: 'Close' }).at(-1)!,
  );
  expect(useAreaStyles.getState().draft).not.toBeNull();
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  await user.click(screen.getByRole('button', { name: 'Enter Kitchen (Kitchen 1)' }));
  expect(useAreaStyles.getState().draft).toBeNull();
  stop();
});

it('does not resurrect an old dialog after hiding and reopening the same view', async () => {
  const user = userEvent.setup(),
    view = render(<RoomNavigator />);
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  view.rerender(<RoomNavigator enabled={false} />);
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  view.rerender(<RoomNavigator />);
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

it('ignores a price response from an old visit instead of reopening its dialog', async () => {
  const user = userEvent.setup(),
    response = deferred<Response>();
  mockHttp(() => response.promise);
  render(<RoomNavigator />);
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  await user.click(screen.getByRole('button', { name: 'Add a room' }));
  await user.type(screen.getByLabelText('Room name'), 'Old visit');
  await user.click(screen.getByRole('button', { name: 'Check price' }));
  act(() => useAreas.setState({ viewEpoch: 'new-visit' }));
  await act(async () => response.resolve(jsonResponse({ status: 'available', price: 200 })));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

it('traps Tab, dismisses with Escape and restores focus to Rooms', async () => {
  const user = userEvent.setup();
  render(<RoomNavigator />);
  const trigger = screen.getByRole('button', { name: 'Rooms' });
  await user.click(trigger);
  const close = within(screen.getByRole('dialog'))
    .getAllByRole('button', { name: 'Close' })
    .at(-1)!;
  expect(close).toHaveFocus();
  await user.tab({ shift: true });
  expect(screen.getByRole('button', { name: 'Add a room' })).toHaveFocus();
  await user.tab();
  expect(close).toHaveFocus();
  await user.click(screen.getByRole('button', { name: 'Rename Kitchen (Kitchen 1)' }));
  await user.tab();
  expect(
    within(screen.getByRole('dialog')).getAllByRole('button', { name: 'Close' }).at(-1)!,
  ).toHaveFocus();
  await user.keyboard('{Escape}');
  expect(trigger).toHaveFocus();
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

it('keeps one usable dialog through StrictMode setup and cleanup', async () => {
  const user = userEvent.setup();
  render(
    <StrictMode>
      <RoomNavigator />
    </StrictMode>,
  );
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  expect(screen.getAllByRole('dialog')).toHaveLength(1);
  await user.click(screen.getByRole('button', { name: 'Go there' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(useAreas.getState().activeAreaId).toBe(fixture.areas[1].id);
});

it('puts Rooms first in the quiet thumb dock', async () => {
  const open = vi.fn(),
    user = userEvent.setup();
  render(<RoomControls onRooms={open} partnerName="Ben" />);
  const toolbar = screen.getByRole('toolbar', { name: 'Room actions' });
  expect(within(toolbar).getAllByRole('button')[0]).toHaveAccessibleName('Rooms');
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  expect(open).toHaveBeenCalledOnce();
});
