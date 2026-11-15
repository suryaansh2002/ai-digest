import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { resetFavouriteMemory, readFavourites, scopeKey } from '../src/data/favourites';
import { useItems } from '../src/data/items';
import { useSession } from '../src/data/session';
import { useEdit } from '../src/features/decorate/editStore';
import { InventorySheet } from '../src/features/decorate/InventorySheet';
import { ShopPanel } from '../src/features/shop/ShopPanel';
import { makeItem } from './fixtures/data';
import { componentHome } from './support/components';

let home: ReturnType<typeof componentHome>;
beforeEach(() => {
  localStorage.clear();
  resetFavouriteMemory();
  home = componentHome();
  useSession.setState({ room: { ...home.room, coins: 5000 } });
});
const star = (name: string) => screen.getByRole('button', { name: `Favourite ${name}` });
const chip = (name: RegExp | string) => screen.getByRole('button', { name });
const cards = () => screen.getAllByRole('listitem');

describe('finding furniture and decor in the Shop', () => {
  it('lists the rooms that have pieces, and only those', () => {
    render(<ShopPanel />);
    const group = screen.getByRole('group', { name: 'Filter by room' });
    for (const room of [
      'All',
      /Favourites/,
      'Bedroom',
      'Kitchen',
      'Living room',
      'Bathroom',
      'Study',
    ])
      expect(within(group).getByRole('button', { name: room })).toBeInTheDocument();
  });

  it('filters by room and says how much it is hiding, then shows everything again', async () => {
    const user = userEvent.setup();
    render(<ShopPanel />);
    const all = cards().length;
    await user.click(chip('Bedroom'));
    expect(chip('Bedroom')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText('Olive double bed')).toBeInTheDocument();
    expect(screen.queryByText('Cream fridge')).not.toBeInTheDocument();
    expect(cards().length).toBeLessThan(all);
    expect(screen.getByRole('status')).toHaveTextContent(`Showing ${cards().length} of ${all}`);
    await user.click(screen.getByRole('button', { name: 'Show everything' }));
    expect(cards()).toHaveLength(all);
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('searches by name, combines it with a room, and explains an empty result', async () => {
    const user = userEvent.setup();
    render(<ShopPanel />);
    await user.type(screen.getByRole('searchbox', { name: 'Search furniture' }), 'FRIDGE');
    expect(screen.getByText('Cream fridge')).toBeInTheDocument();
    expect(screen.getByText('Charcoal fridge')).toBeInTheDocument();
    expect(cards()).toHaveLength(2);
    await user.click(chip('Bedroom'));
    expect(screen.getByRole('status')).toHaveTextContent('Nothing matches');
    await user.click(screen.getByRole('button', { name: 'Clear search' }));
    expect(screen.getByText('Olive double bed')).toBeInTheDocument();
  });

  it('stars a piece, shows it under Favourites, and remembers it across a reload', async () => {
    const user = userEvent.setup();
    const view = render(<ShopPanel />);
    expect(star('Cream fridge')).toHaveAttribute('aria-pressed', 'false');
    await user.click(star('Cream fridge'));
    await user.click(star('Olive double bed'));
    expect(star('Cream fridge')).toHaveAttribute('aria-pressed', 'true');
    expect(chip(/Favourites/)).toHaveTextContent('Favourites (2)');
    await user.click(chip(/Favourites/));
    expect(cards()).toHaveLength(2);
    // Saved for this account and house on this device, and still there after a reload.
    expect(readFavourites(scopeKey(home.profile.id, home.room.id)).sort()).toEqual([
      'bed_double_olive',
      'kitchen_fridge',
    ]);
    view.unmount();
    resetFavouriteMemory();
    render(<ShopPanel />);
    expect(chip(/Favourites/)).toHaveTextContent('Favourites (2)');
    await user.click(star('Cream fridge'));
    expect(chip(/Favourites/)).toHaveTextContent('Favourites (1)');
  });

  it('keeps buying exactly as before', async () => {
    render(<ShopPanel />);
    const fridge = screen.getByText('Cream fridge').closest('li')!;
    expect(within(fridge).getByRole('button', { name: 'Buy' })).toBeEnabled();
  });

  it('offers search and stars only where there is a lot to look through', async () => {
    const user = userEvent.setup();
    render(<ShopPanel />);
    for (const tab of ['Food', 'Eggs', 'Walls', 'Floors']) {
      await user.click(screen.getByRole('tab', { name: tab }));
      expect(screen.queryByRole('searchbox')).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /^Favourite / })).not.toBeInTheDocument();
    }
    await user.click(screen.getByRole('tab', { name: 'Decor' }));
    expect(screen.getByRole('searchbox', { name: 'Search decor' })).toBeInTheDocument();
  });

  it('starts each tab with no filter, so nothing looks missing after switching', async () => {
    const user = userEvent.setup();
    render(<ShopPanel />);
    await user.click(chip('Kitchen'));
    await user.click(screen.getByRole('tab', { name: 'Decor' }));
    expect(chip('All')).toHaveAttribute('aria-pressed', 'true');
  });
});

describe('finding furniture in the Inventory', () => {
  beforeEach(() => {
    useEdit.setState({ editing: true, inventoryOpen: true });
    useItems.setState({
      items: [
        makeItem({
          id: 'a',
          item_key: 'bed_double_olive',
          is_placed: false,
          tile_x: null,
          tile_y: null,
        }),
        makeItem({
          id: 'b',
          item_key: 'bed_double_olive',
          is_placed: false,
          tile_x: null,
          tile_y: null,
        }),
        makeItem({
          id: 'c',
          item_key: 'kitchen_fridge',
          is_placed: false,
          tile_x: null,
          tile_y: null,
        }),
        makeItem({ id: 'd', item_key: 'sofa_basic', is_placed: false, tile_x: null, tile_y: null }),
      ],
    });
  });

  it('filters stored pieces by room, keeping each count truthful', async () => {
    const user = userEvent.setup();
    render(<InventorySheet />);
    expect(screen.getByRole('button', { name: /Olive double bed\s*x2/ })).toBeInTheDocument();
    await user.click(chip('Kitchen'));
    expect(screen.queryByRole('button', { name: /^Olive double bed/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Cream fridge\s*x1/ })).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Showing 1 of 3');
  });

  it('searches, stars and finds favourites among stored pieces', async () => {
    const user = userEvent.setup();
    render(<InventorySheet />);
    await user.type(screen.getByRole('searchbox', { name: 'Search stored pieces' }), 'sofa');
    expect(screen.getByRole('button', { name: /^Little sofa/ })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Clear search' }));
    await user.click(star('Little sofa'));
    await user.click(chip(/Favourites/));
    expect(screen.getByRole('button', { name: /^Little sofa/ })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Cream fridge/ })).not.toBeInTheDocument();
  });

  it('still says so when nothing is stored, and has no filters then', () => {
    useItems.setState({ items: [] });
    render(<InventorySheet />);
    expect(screen.getByText(/Nothing in storage/)).toBeInTheDocument();
    expect(screen.queryByRole('searchbox')).not.toBeInTheDocument();
  });
});
