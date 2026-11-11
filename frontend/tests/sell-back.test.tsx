import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { sellItem, sellValue, useItems } from '../src/data/items';
import { useSession } from '../src/data/session';
import * as feedback from '../src/features/decorate/editStore';
import { useEdit } from '../src/features/decorate/editStore';
import { InventorySheet } from '../src/features/decorate/InventorySheet';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { makeItem } from './fixtures/data';
import { apiError, jsonResponse, mockHttp } from './support/http';

const NOW = Date.parse('2026-10-31T12:00:00Z');
const daysAgo = (n: number) => new Date(NOW - n * 86_400_000).toISOString();
const stored = (over = {}) =>
  makeItem({
    is_placed: false,
    tile_x: null,
    tile_y: null,
    purchase_price: 15,
    created_at: daysAgo(1),
    ...over,
  });

describe('what the store pays for a piece', () => {
  it('is the full price in the first week, then 1 coin less per further full week, down to half', () => {
    expect(sellValue(stored({ created_at: daysAgo(0) }), NOW)).toBe(15);
    expect(sellValue(stored({ created_at: daysAgo(6.9) }), NOW)).toBe(15);
    expect(sellValue(stored({ created_at: daysAgo(7) }), NOW)).toBe(14);
    expect(sellValue(stored({ created_at: daysAgo(22) }), NOW)).toBe(12);
    expect(sellValue(stored({ created_at: daysAgo(900) }), NOW)).toBe(8); // never below half, rounded up
    expect(sellValue(stored({ purchase_price: 100, created_at: daysAgo(900) }), NOW)).toBe(50);
    expect(sellValue(stored({ purchase_price: 100, created_at: daysAgo(49 * 7) }), NOW)).toBe(51);
    expect(sellValue(stored({ purchase_price: 1, created_at: daysAgo(900) }), NOW)).toBe(1);
  });

  it('is nothing for what cannot be sold back', () => {
    // A free piece with no Shop price cannot be sold: a starter piece can, see below.
    expect(
      sellValue(stored({ item_key: 'a_free_piece_from_the_future', purchase_price: 0 }), NOW),
    ).toBeNull();
    expect(sellValue(stored({ purchase_price: undefined }), NOW)).toBeNull(); // an older schema
    expect(sellValue(stored({ created_at: undefined }), NOW)).toBeNull();
    expect(sellValue(makeItem({ purchase_price: 15, created_at: daysAgo(1) }), NOW)).toBeNull(); // placed
    expect(sellValue(stored({ item_key: 'a_piece_from_the_future' }), NOW)).toBeNull();
  });
});

describe('free starter pieces', () => {
  it('are worth their full Shop price, with no depreciation', () => {
    // Little sofa 60; Leafy plant 20; Small table 40; Cozy bed 70.
    const free = (item_key: string, age: number) =>
      stored({ item_key, purchase_price: 0, created_at: daysAgo(age) });
    expect(sellValue(free('sofa_basic', 0), NOW)).toBe(60);
    expect(sellValue(free('sofa_basic', 900), NOW)).toBe(60);
    expect(sellValue(free('plant_basic', 3), NOW)).toBe(20);
    expect(sellValue(free('table_basic', 3), NOW)).toBe(40);
    expect(sellValue(free('bed_basic', 3), NOW)).toBe(70);
    // Even without a purchase date (an older schema row), and never while placed.
    expect(
      sellValue(stored({ item_key: 'bed_basic', purchase_price: 0, created_at: undefined }), NOW),
    ).toBe(70);
    expect(sellValue(makeItem({ item_key: 'bed_basic', purchase_price: 0 }), NOW)).toBeNull();
  });

  it('a copy bought later follows the normal one-week rule instead', () => {
    expect(
      sellValue(
        stored({ item_key: 'sofa_basic', purchase_price: 60, created_at: daysAgo(1) }),
        NOW,
      ),
    ).toBe(60);
  });
});

describe('selling through the server', () => {
  beforeEach(() => {
    componentHome();
  });

  it('removes the piece and refreshes the wallet once the server has paid', async () => {
    const item = stored();
    useItems.setState({ items: [item, makeItem({ id: 'other' })] });
    const calls = mockHttp(({ url }) => {
      if (url.pathname.endsWith('/rpc/sell_item')) return jsonResponse(15);
      return jsonResponse(useSession.getState().room);
    });
    const room = useSession.getState().room!;
    expect(await sellItem(room.id, item.id)).toEqual({ error: null, refund: 15 });
    expect(calls[0].body).toEqual({ p_room: room.id, p_item: item.id });
    expect(useItems.getState().items.map((i) => i.id)).toEqual(['other']);
  });

  it('keeps the piece when the server refuses, with a plain message', async () => {
    const item = stored();
    useItems.setState({ items: [item] });
    mockHttp(() => apiError('item_must_be_stored', 400));
    const result = await sellItem(useSession.getState().room!.id, item.id);
    expect(result.error).toBe('Store it in your inventory first.');
    expect(useItems.getState().items).toHaveLength(1);
  });

  it('rereads the inventory when the other person already sold it', async () => {
    const item = stored();
    useItems.setState({ items: [item] });
    const calls = mockHttp(({ url }) =>
      url.pathname.endsWith('/rpc/sell_item') ? apiError('item_not_found', 400) : jsonResponse([]),
    );
    const result = await sellItem(useSession.getState().room!.id, item.id);
    expect(result.error).toBe('That piece was already sold or removed.');
    await vi.waitFor(() => expect(calls.some((c) => c.url.pathname.endsWith('/items'))).toBe(true));
    await vi.waitFor(() => expect(useItems.getState().items).toEqual([]));
  });

  it('does nothing offline', async () => {
    useOnline.setState({ online: false });
    const calls = mockHttp(() => jsonResponse(1));
    const result = await sellItem(useSession.getState().room!.id, 'x');
    expect(result.error).toBeTruthy();
    expect(calls).toHaveLength(0);
  });
});

describe('the inventory sell button', () => {
  beforeEach(() => {
    componentHome();
    useEdit.setState({ inventoryOpen: true });
  });

  async function show() {
    await act(async () => {
      render(<InventorySheet />);
    });
  }

  it('offers a sale for bought pieces and free starter pieces, showing what they pay', async () => {
    useItems.setState({
      items: [
        stored({ id: 'bought' }),
        stored({ id: 'starter', item_key: 'plant_basic', purchase_price: 0 }),
      ],
    });
    await show();
    expect(
      screen.getByRole('button', { name: 'Sell Round stool for 15 coins' }),
    ).toBeInTheDocument();
    // The free starter plant can be sold too, for its Shop price.
    expect(
      screen.getByRole('button', { name: 'Sell Leafy plant for 20 coins' }),
    ).toBeInTheDocument();
  });

  it('asks first, names the amount, and sells the most valuable copy', async () => {
    const sold = vi.fn();
    useItems.setState({
      items: [
        stored({ id: 'old', created_at: daysAgo(30) }),
        stored({ id: 'new', created_at: daysAgo(1) }),
      ],
    });
    const calls = mockHttp(({ url }) => {
      if (url.pathname.endsWith('/rpc/sell_item')) {
        sold();
        return jsonResponse(15);
      }
      return jsonResponse(useSession.getState().room);
    });
    await show();
    await userEvent.click(screen.getByRole('button', { name: 'Sell Round stool for 15 coins' }));
    const dialog = screen.getByRole('alertdialog');
    expect(dialog).toHaveTextContent(/back to the store for 15 coins/);
    expect(within(dialog).getByText(/more than one/)).toBeInTheDocument();
    expect(sold).not.toHaveBeenCalled(); // nothing is sold until you confirm
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sell' }));
    await vi.waitFor(() => expect(sold).toHaveBeenCalled());
    expect(calls.find((c) => c.url.pathname.endsWith('/rpc/sell_item'))!.body).toMatchObject({
      p_item: 'new',
    });
    await vi.waitFor(() => expect(useItems.getState().items.map((i) => i.id)).toEqual(['old']));
    expect(feedback.toast).toHaveBeenCalledWith('Sold Round stool for 15 coins.');
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });

  it('can be cancelled without selling', async () => {
    useItems.setState({ items: [stored()] });
    const calls = mockHttp(() => jsonResponse(15));
    await show();
    await userEvent.click(screen.getByRole('button', { name: /^Sell Round stool/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Keep it' }));
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(calls).toHaveLength(0);
    expect(useItems.getState().items).toHaveLength(1);
  });

  it('is switched off while offline', async () => {
    useItems.setState({ items: [stored()] });
    useOnline.setState({ online: false });
    await show();
    expect(screen.getByRole('button', { name: /^Sell Round stool/ })).toBeDisabled();
  });
});
