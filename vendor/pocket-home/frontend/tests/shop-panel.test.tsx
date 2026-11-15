import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { ShopPanel } from '../src/features/shop/ShopPanel';
import { useItems } from '../src/data/items';
import { useSession } from '../src/data/session';
import { useOnline } from '../src/lib/online';
import { toast } from '../src/features/decorate/editStore';
import { makeItem, makeEgg } from './fixtures/data';
import { componentHome } from './support/components';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

let home: ReturnType<typeof componentHome>;
beforeEach(() => {
  home = componentHome();
});

function card(name: string) {
  const item = screen.getByText(name).closest('li');
  if (!item) throw new Error(`Missing catalog card: ${name}`);
  return within(item);
}

describe('shop controls', () => {
  it('buys a prepared-sheet item at its exact price and retains its key in inventory', async () => {
    const user = userEvent.setup();
    useSession.setState({ room: { ...home.room, coins: 139 } });
    const calls = mockHttp(({ url }) =>
      url.pathname.endsWith('/buy_item')
        ? jsonResponse(makeItem({ id: 'fridge', item_key: 'kitchen_fridge', is_placed: false }))
        : jsonResponse({ ...home.room, coins: 0 }),
    );
    render(<ShopPanel />);
    expect(
      card('Cream fridge').getByRole('button', { name: /^(Buy|Not enough coins|Offline)$/ }),
    ).toBeDisabled();
    const icon = screen
      .getByText('Cream fridge')
      .closest('li')!
      .querySelector('[style*="background-image"]');
    expect(icon).toHaveStyle({ backgroundImage: 'url(/assets/rooms/furniture.png)' });
    act(() => useSession.setState({ room: { ...home.room, coins: 140 } }));
    await user.click(card('Cream fridge').getByRole('button', { name: 'Buy' }));
    expect(calls.find((call) => call.url.pathname.endsWith('/buy_item'))?.body).toEqual({
      p_room: home.room.id,
      p_item_key: 'kitchen_fridge',
    });
    expect(useItems.getState().items).toEqual([
      expect.objectContaining({ item_key: 'kitchen_fridge', is_placed: false }),
    ]);
    expect(useSession.getState().room?.coins).toBe(0);
    expect(card('Cream fridge').getByText(/own 1/)).toBeInTheDocument();
  });

  it('shows purchasable catalog entries, ownership counts and tab selection', async () => {
    const user = userEvent.setup();
    useItems.setState({ items: [makeItem(), makeItem({ id: 'second' })] });
    render(<ShopPanel />);
    expect(screen.getByRole('tab', { name: 'Furniture' })).toHaveAttribute('aria-selected', 'true');
    expect(card('Round stool').getByText(/own 2/)).toBeInTheDocument();
    // The starter pieces are for sale too (#95), at their Shop price.
    expect(card('Cozy bed').getByText(/70/)).toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: 'Food' }));
    expect(screen.getByRole('tab', { name: 'Food' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('Berry treat')).toBeInTheDocument();
    expect(screen.queryByText('Round stool')).not.toBeInTheDocument();
  });

  it('blocks unaffordable items but enables an item at the exact price', async () => {
    const user = userEvent.setup();
    useSession.setState({ room: { ...home.room, coins: 14 } });
    render(<ShopPanel />);
    const buy = card('Round stool').getByRole('button', {
      name: /^(Buy|Not enough coins|Offline)$/,
    });
    expect(buy).toBeDisabled();
    await user.click(buy);
    expect(fetch).not.toHaveBeenCalled();
    act(() => useSession.setState({ room: { ...home.room, coins: 15 } }));
    expect(card('Round stool').getByRole('button', { name: 'Buy' })).toBeEnabled();
  });

  it('prevents duplicate purchases while pending and adds the bought inventory item', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    const calls = mockHttp(({ url }) =>
      url.pathname.endsWith('/buy_item')
        ? pending.promise
        : jsonResponse({ ...home.room, coins: 185 }),
    );
    render(<ShopPanel />);
    const buy = card('Round stool').getByRole('button', { name: 'Buy' });
    await user.click(buy);
    expect(buy).toBeDisabled();
    await user.click(buy);
    expect(calls.filter((call) => call.url.pathname.endsWith('/buy_item'))).toHaveLength(1);
    await act(async () => pending.resolve(jsonResponse(makeItem({ is_placed: false }))));
    expect(card('Round stool').getByText(/own 1/)).toBeInTheDocument();
    expect(card('Round stool').getByRole('button', { name: 'Buy' })).toBeEnabled();
    expect(toast).toHaveBeenCalledWith('Bought Round stool. Find it in your inventory.');
  });

  it('surfaces a purchase failure without adding inventory and permits retry', async () => {
    const user = userEvent.setup();
    mockHttp(() => apiError('not enough coins', 400));
    render(<ShopPanel />);
    await user.click(card('Round stool').getByRole('button', { name: 'Buy' }));
    expect(toast).toHaveBeenCalledWith("You don't have enough coins.");
    expect(useItems.getState().items).toEqual([]);
    expect(card('Round stool').getByRole('button', { name: 'Buy' })).toBeEnabled();
  });

  it('routes egg purchases to the nursery RPC', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(({ url }) =>
      jsonResponse(url.pathname.endsWith('/buy_egg') ? makeEgg() : home.room),
    );
    render(<ShopPanel />);
    await user.click(screen.getByRole('tab', { name: 'Eggs' }));
    await user.click(card('Forest egg').getByRole('button', { name: 'Buy' }));
    expect(calls[0].url.pathname).toBe('/rest/v1/rpc/buy_egg');
    expect(calls[0].body).toEqual({ p_room: home.room.id });
    expect(toast).toHaveBeenCalledWith('Egg bought. It hatches in 30 minutes. Check the Pets tab.');
  });

  it.each(['Walls', 'Floors'])(
    'applies %s through optimistic state and rolls back a rejected change',
    async (tab) => {
      const user = userEvent.setup();
      mockHttp(() => apiError());
      render(<ShopPanel />);
      await user.click(screen.getByRole('tab', { name: tab }));
      expect(screen.getByRole('button', { name: 'In use' })).toBeDisabled();
      const target = tab === 'Walls' ? 'Sunny wall' : 'Red brick';
      await user.click(card(target).getByRole('button', { name: 'Use' }));
      expect(toast).toHaveBeenCalledWith("Couldn't change that. Try again.");
      expect(useSession.getState().room).toEqual(home.room);
      mockHttp(() => new Response(null, { status: 204 }));
      await user.click(card(target).getByRole('button', { name: 'Use' }));
      expect(card(target).getByRole('button', { name: 'In use' })).toBeDisabled();
    },
  );

  it('disables purchases and theme changes offline and recovers on reconnect', async () => {
    const user = userEvent.setup();
    render(<ShopPanel />);
    act(() => useOnline.setState({ online: false }));
    expect(card('Round stool').getByRole('button', { name: 'Offline' })).toBeDisabled();
    await user.click(screen.getByRole('tab', { name: 'Walls' }));
    const use = card('Sunny wall').getByRole('button', { name: 'Use' });
    expect(use).toBeDisabled();
    expect(use).toHaveAttribute('title', "You're offline");
    await user.click(use);
    expect(fetch).not.toHaveBeenCalled();
    act(() => useOnline.setState({ online: true }));
    expect(use).toBeEnabled();
  });
});
