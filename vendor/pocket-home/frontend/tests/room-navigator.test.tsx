import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it } from 'vitest';
import { RoomNavigator } from '../src/features/room/RoomNavigator';
import { useAreas } from '../src/data/areas';
import { useSession } from '../src/data/session';
import { areaFixture } from './fixtures/areas';
import { componentHome } from './support/components';
import { apiError, jsonResponse, mockHttp } from './support/http';

beforeEach(() => {
  componentHome();
  localStorage.clear();
});
it('switches the local room without changing household identity', async () => {
  const user = userEvent.setup();
  render(<RoomNavigator />);
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  expect(screen.getByText('4 / 6 rooms')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Enter Bedroom (Bedroom 1)' }));
  expect(useAreas.getState().activeAreaId).toBe(areaFixture().areas[2].id);
  expect(useSession.getState().room?.id).toBe(areaFixture().areas[0].room_id);
});
it('invalidates confirmation when the name changes and reports a changed server price', async () => {
  const user = userEvent.setup();
  const calls = mockHttp(({ url }) =>
    url.pathname.endsWith('/rpc/get_area_quote')
      ? jsonResponse({
          room_id: useSession.getState().room!.id,
          template_key: 'bedroom',
          status: 'available',
          price: 200,
          purchase_ordinal: 1,
          pricing_version: 1,
          house_type_key: 'starter_cottage',
          house_type_version: 1,
        })
      : apiError('area_quote_changed'),
  );
  render(<RoomNavigator />);
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  await user.click(screen.getByRole('button', { name: 'Add a room' }));
  await user.type(screen.getByLabelText('Room name'), 'Guest');
  await user.click(screen.getByRole('button', { name: 'Check price' }));
  expect(screen.getByRole('button', { name: 'Buy room for 200 coins' })).toBeInTheDocument();
  await user.type(screen.getByLabelText('Room name'), ' room');
  expect(screen.queryByRole('button', { name: 'Buy room for 200 coins' })).not.toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Check price' }));
  await user.click(screen.getByRole('button', { name: 'Buy room for 200 coins' }));
  expect(screen.getByRole('alert')).toHaveTextContent('confirm again');
  expect(calls.filter((c) => c.url.pathname.endsWith('/rpc/buy_area'))).toHaveLength(1);
});
it('keeps rename and buying disabled for a saved copy after the network returns', async () => {
  const user = userEvent.setup();
  act(() => useSession.setState({ fromSnapshot: true }));
  render(<RoomNavigator />);
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  expect(screen.getByRole('button', { name: 'Add a room' })).toBeDisabled();
  for (const button of screen.getAllByRole('button', { name: /^Rename / }))
    expect(button).toBeDisabled();
});

it('says the house is being updated, not that it is a saved copy, when the database is behind', () => {
  useAreas.setState({ status: 'legacy', complete: false, activeAreaId: null });
  useSession.setState({ fromSnapshot: false });
  render(<RoomNavigator />);
  expect(screen.getByText(/House update in progress · read only/)).toBeInTheDocument();
  expect(screen.queryByText(/Saved living room/)).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Rooms' })).not.toBeInTheDocument();
});

it('still calls an offline v1 copy a saved living room', () => {
  useAreas.setState({ status: 'legacy', complete: false, activeAreaId: null });
  useSession.setState({ fromSnapshot: true });
  render(<RoomNavigator />);
  expect(screen.getByText('Saved living room · read only')).toBeInTheDocument();
});
