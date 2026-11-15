import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { SleepScreen } from '../src/features/room/SleepScreen';
import { useFurnitureUi } from '../src/features/room/furnitureUi';
import { useTogether } from '../src/data/together';
import { useAreas } from '../src/data/areas';
import { bus } from '../src/game/bus';

const posed = { key: 'k', epoch: 'e1', item: 'bed-1', name: 'Bed', status: 'posed' as const };
const sleeping = { item: 'bed-1', kind: 'sleep' as const, area: 'a' };

beforeEach(() => {
  useAreas.setState({ viewEpoch: 'e1' });
  useFurnitureUi.setState({ activity: posed });
  useTogether.setState({ resting: sleeping, together: null });
});
afterEach(() => {
  useFurnitureUi.setState({ activity: null });
  useTogether.setState({ resting: null, together: null });
  vi.restoreAllMocks();
});

it('dims the room with a calm Zzz screen while I am asleep, and says how to wake', () => {
  render(<SleepScreen />);
  expect(screen.getByRole('button', { name: 'Wake up' })).toBeInTheDocument();
  expect(screen.getByText('Sleeping…')).toBeInTheDocument();
  expect(screen.getByText('Tap anywhere to wake up')).toBeInTheDocument();
});

it('says so when my partner is asleep beside me', () => {
  useTogether.setState({ together: { ...sleeping, partner: 'them' } });
  render(<SleepScreen />);
  expect(screen.getByText('Sleeping together…')).toBeInTheDocument();
});

it('wakes me with one tap, the same as standing up', async () => {
  const leave = vi.fn();
  const off = bus.on('furnitureLeave', leave);
  render(<SleepScreen />);
  await userEvent.click(screen.getByRole('button', { name: 'Wake up' }));
  expect(leave).toHaveBeenCalledWith({ epoch: 'e1' });
  off();
});

it('is gone the moment I am awake, standing up, or only sitting', () => {
  render(<SleepScreen />);
  act(() => useTogether.setState({ resting: null }));
  expect(screen.queryByRole('button', { name: 'Wake up' })).toBeNull();
  act(() => useTogether.setState({ resting: { ...sleeping, kind: 'sit' } }));
  expect(screen.queryByRole('button', { name: 'Wake up' })).toBeNull();
  act(() => useTogether.setState({ resting: sleeping }));
  expect(screen.getByRole('button', { name: 'Wake up' })).toBeInTheDocument();
});

it('does not show while I am still walking to the bed', () => {
  useFurnitureUi.setState({ activity: { ...posed, status: 'approaching' } });
  render(<SleepScreen />);
  expect(screen.queryByRole('button', { name: 'Wake up' })).toBeNull();
});
