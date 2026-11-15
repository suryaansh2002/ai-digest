import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { RoomControls } from '../src/features/room/RoomControls';
import { useFurniturePoses } from '../src/data/furniturePoses';
import { useFurnitureUi } from '../src/features/room/furnitureUi';
import { useItems } from '../src/data/items';
import { useAreas } from '../src/data/areas';
import { bus } from '../src/game/bus';
import { componentHome } from './support/components';
import { makeItem } from './fixtures/data';
beforeEach(() => {
  componentHome();
  useItems.setState({ items: [makeItem({ item_key: 'sofa_basic' })], loaded: true });
  useFurniturePoses.setState({ ready: true, claims: [] });
});
describe('accessible furniture controls', () => {
  it('offers only usable furniture and scopes the request to this room visit', async () => {
    const user = userEvent.setup(),
      request = vi.fn(() => screen.queryByRole('dialog') === null);
    const off = bus.on('furnitureRequest', request);
    render(<RoomControls />);
    await user.click(screen.getByRole('button', { name: 'Sit or sleep' }));
    await user.click(screen.getByRole('button', { name: /Sit.*Little sofa.*2 free/ }));
    expect(request).toHaveBeenCalledWith({ item: 'item-1', epoch: useAreas.getState().viewEpoch });
    expect(
      request.mock.results[0].value,
      'The chooser must be gone before Phaser starts the action',
    ).toBe(true);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    off();
  });
  it('explains offline/old-client unavailability while keeping actions disabled', async () => {
    useFurniturePoses.setState({
      ready: false,
      reason: 'Your partner needs to refresh the app before sharing furniture.',
    });
    const user = userEvent.setup();
    render(<RoomControls />);
    await user.click(screen.getByRole('button', { name: 'Sit or sleep' }));
    expect(screen.getByText(/partner needs to refresh/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Sit.*Little sofa/ })).toBeDisabled();
  });
  it('offers Cancel while walking and Stand up while posed without cancelling another visit', async () => {
    const user = userEvent.setup(),
      leave = vi.fn(),
      off = bus.on('furnitureLeave', leave);
    const activity = {
      key: 'attempt',
      epoch: useAreas.getState().viewEpoch,
      item: 'item-1',
      name: 'Little sofa',
      status: 'approaching' as const,
    };
    useFurnitureUi.setState({ activity });
    render(<RoomControls />);
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(leave).toHaveBeenCalledWith({ epoch: activity.epoch });
    act(() => useFurnitureUi.setState({ activity: { ...activity, status: 'posed' } }));
    expect(screen.getByRole('button', { name: 'Stand up' })).toBeEnabled();
    act(() => useFurnitureUi.setState({ activity: { ...activity, epoch: 'old-visit' } }));
    expect(screen.queryByRole('button', { name: 'Stand up' })).not.toBeInTheDocument();
    off();
  });
});
