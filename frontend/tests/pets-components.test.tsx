import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { PetsPage } from '../src/features/pets/PetsPage';
import { HatchReveal } from '../src/features/pets/HatchReveal';
import { PetSheet } from '../src/features/pets/PetSheet';
import { usePets } from '../src/data/pets';
import { useItems } from '../src/data/items';
import { usePetUi } from '../src/features/pets/petUi';
import { useOnline } from '../src/lib/online';
import { toast } from '../src/features/decorate/editStore';
import { componentHome } from './support/components';
import { makeEgg, makeItem, makePet } from './fixtures/data';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

beforeEach(() => {
  componentHome();
});

describe('pets page', () => {
  it('distinguishes loading, empty nursery and loaded empty pets', () => {
    render(<PetsPage />);
    expect(screen.getByText('Loading...')).toBeInTheDocument();
    expect(screen.getByText('No eggs. Buy one in the Shop.')).toBeInTheDocument();
    act(() => usePets.setState({ loaded: true }));
    expect(screen.queryByText('Loading...')).not.toBeInTheDocument();
    expect(screen.getByText('No pets yet. Hatch an egg to meet one.')).toBeInTheDocument();
  });

  it('shows the countdown and prevents hatching an unready egg', async () => {
    const user = userEvent.setup();
    usePets.setState({ eggs: [makeEgg({ hatches_at: '2026-10-31T12:30:00Z' })], loaded: true });
    render(<PetsPage />);
    expect(screen.getByText('Hatches in 30:00')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Hatch' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Hatch' }));
    expect(fetch).not.toHaveBeenCalled();
  });

  it('hatches a ready egg and opens the new pet reveal', async () => {
    const user = userEvent.setup();
    usePets.setState({ eggs: [makeEgg()], loaded: true });
    mockHttp(() => jsonResponse(makePet()));
    render(
      <>
        <PetsPage />
        <HatchReveal />
      </>,
    );
    await user.click(screen.getByRole('button', { name: 'Hatch' }));
    expect(
      await screen.findByRole('button', { name: 'Biscuit, open details' }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Hatch' })).not.toBeInTheDocument();
    expect(usePetUi.getState().hatched).toBe('pet-1');
    expect(screen.getByRole('dialog', { name: 'New pet' })).toHaveTextContent('It hatched!');
    await user.click(screen.getByRole('button', { name: 'Great' }));
    expect(screen.queryByRole('dialog', { name: 'New pet' })).not.toBeInTheDocument();
    expect(usePetUi.getState().hatched).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Biscuit, open details' }));
    expect(usePetUi.getState().openPetId).toBe('pet-1');
  });

  it('reports a hatch failure and preserves the egg for retry', async () => {
    const user = userEvent.setup();
    usePets.setState({ eggs: [makeEgg()], loaded: true });
    mockHttp(() => apiError('not ready', 400));
    render(<PetsPage />);
    await user.click(screen.getByRole('button', { name: 'Hatch' }));
    expect(toast).toHaveBeenCalledWith("That egg isn't ready yet.");
    expect(screen.getByRole('button', { name: 'Hatch' })).toBeEnabled();
    expect(usePetUi.getState().hatched).toBeNull();
  });

  it('disables ready eggs offline and groups only stored food in the fridge', async () => {
    const user = userEvent.setup();
    usePets.setState({ eggs: [makeEgg()], loaded: true });
    useItems.setState({
      items: [
        makeItem({ id: 'food-1', item_key: 'food_berries', is_placed: false }),
        makeItem({ id: 'food-2', item_key: 'food_berries', is_placed: false }),
        makeItem({ id: 'placed-food', item_key: 'food_bread', is_placed: true }),
        makeItem({ id: 'stool', is_placed: false }),
      ],
    });
    useOnline.setState({ online: false });
    render(<PetsPage />);
    expect(screen.getByText('Berry treat x2')).toBeInTheDocument();
    expect(screen.queryByText(/Bread roll/)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Hatch' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Hatch' }));
    expect(fetch).not.toHaveBeenCalled();
  });

  it('[REG-011] blocks repeated hatching while a request is pending', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    const calls = mockHttp(() => pending.promise);
    usePets.setState({ eggs: [makeEgg()], loaded: true });
    render(<PetsPage />);
    const hatch = screen.getByRole('button', { name: 'Hatch' });
    await user.click(hatch);
    const disabledWhilePending = (hatch as HTMLButtonElement).disabled;
    await user.click(hatch);
    await act(async () => pending.resolve(apiError('not ready', 400)));
    expect(disabledWhilePending).toBe(true);
    expect(calls).toHaveLength(1);
    expect(hatch).toBeEnabled();
    await user.click(hatch);
    expect(calls).toHaveLength(2);
  });
});

function showPet() {
  usePets.setState({
    pets: [makePet({ fullness: 20, last_fed_at: '2026-10-31T12:00:00Z' })],
    loaded: true,
  });
  usePetUi.setState({ openPetId: 'pet-1' });
  useItems.setState({ items: [makeItem({ item_key: 'food_berries', is_placed: false })] });
  render(<PetSheet />);
}

describe('pet details', () => {
  it('shows accessible fullness and an empty fridge hint', () => {
    showPet();
    expect(screen.getByRole('progressbar', { name: 'Fullness' })).toHaveAttribute(
      'aria-valuenow',
      '20',
    );
    act(() => useItems.setState({ items: [] }));
    expect(screen.getByText('No food in your fridge. Buy some in the Shop.')).toBeInTheDocument();
  });

  it('feeds from stored food once and updates the fullness bar', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    const calls = mockHttp(() => pending.promise);
    showPet();
    const feed = screen.getByRole('button', { name: /Berry treat\s*x1/ });
    await user.click(feed);
    expect(feed).toBeDisabled();
    await user.click(feed);
    expect(calls).toHaveLength(1);
    expect(document.querySelector('.pet-food-pop')).toBeNull();
    await act(async () =>
      pending.resolve(jsonResponse(makePet({ fullness: 45, last_fed_at: '2026-10-31T12:00:00Z' }))),
    );
    expect(screen.getByRole('progressbar', { name: 'Fullness' })).toHaveAttribute(
      'aria-valuenow',
      '45',
    );
    expect(screen.queryByRole('button', { name: /Berry treat/ })).not.toBeInTheDocument();
    expect(toast).toHaveBeenCalledWith('Biscuit enjoyed that.');
    expect(document.querySelector('.pet-food-pop')).not.toBeNull();
  });

  it('does not celebrate a feed that resolves after its pet sheet is closed and reopened', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    mockHttp(() => pending.promise);
    showPet();
    await user.click(screen.getByRole('button', { name: /Berry treat\s*x1/ }));
    act(() => usePetUi.setState({ openPetId: null }));
    act(() => usePetUi.setState({ openPetId: 'pet-1' }));
    await act(async () => pending.resolve(jsonResponse(makePet({ fullness: 45 }))));
    expect(document.querySelector('.pet-food-pop')).toBeNull();
    expect(toast).not.toHaveBeenCalledWith('Biscuit enjoyed that.');
  });

  it('expires feeding feedback and cancels its timer when the sheet closes', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    mockHttp(() => jsonResponse(makePet({ fullness: 45 })));
    showPet();
    await act(async () =>
      fireEvent.click(screen.getByRole('button', { name: /Berry treat\s*x1/ })),
    );
    expect(document.querySelector('.pet-food-pop')).not.toBeNull();
    act(() => vi.advanceTimersByTime(1200));
    expect(document.querySelector('.pet-food-pop')).toBeNull();
    act(() => usePetUi.setState({ openPetId: null }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('keeps food after a rejected feed and exposes the failure', async () => {
    const user = userEvent.setup();
    mockHttp(() => apiError('food item not available', 400));
    showPet();
    await user.click(screen.getByRole('button', { name: /Berry treat\s*x1/ }));
    expect(toast).toHaveBeenCalledWith("That food isn't available.");
    expect(document.querySelector('.pet-food-pop')).toBeNull();
    expect(screen.getByRole('button', { name: /Berry treat\s*x1/ })).toBeEnabled();
    expect(screen.getByRole('progressbar', { name: 'Fullness' })).toHaveAttribute(
      'aria-valuenow',
      '20',
    );
  });

  it('cancels the celebration timeout when the sheet closes before it expires', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    mockHttp(() => jsonResponse(makePet({ fullness: 45 })));
    showPet();
    await act(async () =>
      fireEvent.click(screen.getByRole('button', { name: /Berry treat\s*x1/ })),
    );
    expect(document.querySelector('.pet-food-pop')).not.toBeNull();
    expect(vi.getTimerCount()).toBeGreaterThan(0);
    act(() => usePetUi.setState({ openPetId: null }));
    expect(vi.getTimerCount()).toBe(0);
    act(() => vi.advanceTimersByTime(1200));
    expect(document.querySelector('.pet-food-pop')).toBeNull();
  });

  it('renames on blur, trims the saved name and ignores whitespace-only input', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => new Response(null, { status: 204 }));
    showPet();
    const input = screen.getByLabelText('Name');
    await user.clear(input);
    await user.type(input, '  Cookie  ');
    await user.tab();
    expect(calls[0].body).toEqual({ name: 'Cookie' });
    expect(input).toHaveValue('Cookie');
    await user.clear(input);
    await user.type(input, '   ');
    await user.tab();
    expect(calls).toHaveLength(1);
    expect(input).toHaveValue('Cookie');
  });

  it('blocks feeding offline and closes the details sheet', async () => {
    const user = userEvent.setup();
    showPet();
    act(() => useOnline.setState({ online: false }));
    expect(screen.getByLabelText('Name')).toBeDisabled();
    expect(screen.getByRole('button', { name: /Berry treat\s*x1/ })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: /Berry treat\s*x1/ }));
    expect(fetch).not.toHaveBeenCalled();
    await user.click(
      within(screen.getByRole('dialog')).getAllByRole('button', { name: 'Close' }).at(-1)!,
    );
    expect(usePetUi.getState().openPetId).toBeNull();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('[REG-010] prevents renaming a pet while offline', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => new Response(null, { status: 204 }));
    showPet();
    await user.clear(screen.getByLabelText('Name'));
    await user.type(screen.getByLabelText('Name'), 'Offline name');
    act(() => useOnline.setState({ online: false }));
    await user.tab();
    expect(screen.getByLabelText('Name')).toBeDisabled();
    expect(calls).toHaveLength(0);
    expect(usePets.getState().pets[0].name).toBe('Biscuit');
  });
});
