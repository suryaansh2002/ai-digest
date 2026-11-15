import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { EditOverlay } from '../src/features/decorate/EditOverlay';
import { useEdit, toast } from '../src/features/decorate/editStore';
import { useItems } from '../src/data/items';
import { makeItem } from './fixtures/data';
import { componentHome } from './support/components';
import { apiError, jsonResponse, mockHttp } from './support/http';

beforeEach(() => {
  componentHome();
});

describe('room edit controls', () => {
  it('draws nothing when not editing: the Edit entry lives in the room dock', () => {
    const { container } = render(<EditOverlay />);
    expect(container).toBeEmptyDOMElement();
  });

  it('shows the toolbar with Done as the one primary button, and dock-style buttons for the rest', async () => {
    const user = userEvent.setup();
    useEdit.setState({ editing: true });
    const { container } = render(<EditOverlay />);
    const done = screen.getByRole('button', { name: 'Done' });
    expect(done.className).toContain('pixel-btn');
    expect(screen.getByRole('button', { name: 'Inventory' }).className).toContain('dock-btn');
    // Switching rooms lives in the room name chip, not in the Edit toolbar.
    expect(screen.queryByRole('button', { name: 'Rooms' })).not.toBeInTheDocument();
    expect(container.querySelectorAll('.pixel-btn')).toHaveLength(1);
    await user.click(done);
    expect(useEdit.getState().editing).toBe(false);
  });

  it('groups stored furniture and excludes food and placed items from inventory', async () => {
    const user = userEvent.setup();
    useEdit.setState({ editing: true });
    useItems.setState({
      items: [
        makeItem({ id: 'stored-1', is_placed: false }),
        makeItem({ id: 'stored-2', is_placed: false }),
        makeItem({ id: 'food', item_key: 'food_berries', is_placed: false }),
        makeItem({ id: 'placed', item_key: 'plant_small' }),
      ],
    });
    render(<EditOverlay />);
    await user.click(screen.getByRole('button', { name: 'Inventory' }));
    expect(screen.getByRole('dialog', { name: 'Inventory' })).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /Berry treat|Small plant/ }),
    ).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Round stool\s*x2/ }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(useEdit.getState().placingId).toBe('stored-1');
    expect(screen.getByRole('button', { name: 'Place item' })).toBeDisabled();
  });

  it('shows placement rejection reasons and submits only a valid ghost position', async () => {
    const user = userEvent.setup();
    useItems.setState({ items: [makeItem({ is_placed: false })] });
    useEdit.setState({
      editing: true,
      placingId: 'item-1',
      ghost: { x: 5, y: 6, ok: false, reason: 'That spot is blocked.' },
    });
    const calls = mockHttp(() => new Response(null, { status: 204 }));
    render(<EditOverlay />);
    expect(screen.getByRole('status')).toHaveTextContent('That spot is blocked.');
    await user.click(screen.getByRole('button', { name: 'Place item' }));
    expect(calls).toHaveLength(0);
    act(() => useEdit.setState({ ghost: { x: 5, y: 6, ok: true, reason: null } }));
    await user.click(screen.getByRole('button', { name: 'Place item' }));
    expect(calls[0].body).toMatchObject({
      p_is_placed: true,
      p_tile_x: 5,
      p_tile_y: 6,
      p_item: 'item-1',
      p_area: '00000000-0000-4000-8000-000000000010',
    });
    expect(screen.queryByRole('button', { name: 'Place item' })).not.toBeInTheDocument();
  });

  it('keeps a failed placement selected and restores inventory state', async () => {
    const user = userEvent.setup();
    const item = makeItem({ is_placed: false, tile_x: null, tile_y: null });
    useItems.setState({ items: [item] });
    useEdit.setState({
      editing: true,
      placingId: item.id,
      ghost: { x: 5, y: 6, ok: true, reason: null },
    });
    mockHttp(() => apiError());
    render(<EditOverlay />);
    await user.click(screen.getByRole('button', { name: 'Place item' }));
    expect(useItems.getState().items).toEqual([item]);
    expect(useEdit.getState().placingId).toBe(item.id);
    expect(toast).toHaveBeenCalledWith('Something went wrong. Please try again.');
  });

  it('flips a selected item and rolls back a refused store action', async () => {
    const user = userEvent.setup();
    useItems.setState({ items: [makeItem()] });
    useEdit.setState({ editing: true, selectedId: 'item-1' });
    mockHttp(() => new Response(null, { status: 204 }));
    render(<EditOverlay />);
    await user.click(screen.getByRole('button', { name: 'Flip' }));
    expect(useItems.getState().items[0].flipped).toBe(true);
    mockHttp(() => apiError());
    await user.click(screen.getByRole('button', { name: 'Store' }));
    expect(useItems.getState().items[0].is_placed).toBe(true);
    expect(toast).toHaveBeenCalledWith('Something went wrong. Please try again.');
  });

  it('cancels placement and resets all edit selections when done', async () => {
    const user = userEvent.setup();
    useItems.setState({ items: [makeItem()] });
    useEdit.setState({
      editing: true,
      placingId: 'item-1',
      ghost: { x: 1, y: 1, ok: true, reason: null },
    });
    render(<EditOverlay />);
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(useEdit.getState().placingId).toBeNull();
    expect(useEdit.getState().ghost).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Done' }));
    expect(useEdit.getState()).toMatchObject({
      editing: false,
      selectedId: null,
      placingId: null,
      inventoryOpen: false,
    });
  });

  it.each(['Flip', 'Store', 'Place item'])(
    '[REG-009] prevents %s after the connection drops during editing',
    async (action) => {
      const user = userEvent.setup();
      const item = makeItem();
      useItems.setState({ items: [item] });
      useEdit.setState({
        editing: true,
        selectedId: action === 'Place item' ? null : item.id,
        placingId: action === 'Place item' ? item.id : null,
        ghost: { x: 5, y: 6, ok: true, reason: null },
      });
      const calls = mockHttp(() => jsonResponse(null, 200));
      render(<EditOverlay />);
      act(() => window.dispatchEvent(new Event('offline')));
      await user.click(screen.getByRole('button', { name: action }));
      expect(calls).toHaveLength(0);
      expect(useItems.getState().items).toEqual([item]);
    },
  );
});
