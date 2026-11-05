import { act, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useSession } from '../src/data/session';
import { useEdit } from '../src/features/decorate/editStore';
import { RoomView } from '../src/features/room/RoomView';
import { componentHome } from './support/components';
import { captureAudioScope } from '../src/lib/sound';

// Phaser is a browser boundary: replace the game factory, keep RoomView and its overlays real.
vi.mock('../src/game/createGame', () => ({
  createRoomGame: (_host: HTMLElement, options: { onReady: () => void }) => {
    queueMicrotask(options.onReady);
    return {
      destroy: () => undefined,
      fps: () => 60,
      scene: { setThemes: () => undefined, setMe: () => undefined },
    };
  },
}));

beforeEach(() => {
  componentHome();
  useEdit.setState({ editing: false });
  Object.defineProperty(document, 'fonts', {
    configurable: true,
    value: { load: () => Promise.resolve([]) },
  });
});

describe('room overlays', () => {
  it('invalidates late action sounds when the canvas host is destroyed', async () => {
    const { unmount } = render(<RoomView />);
    await screen.findByRole('button', { name: 'Edit room' });
    const scope = captureAudioScope();
    unmount();
    expect(captureAudioScope()).toBeGreaterThan(scope);
  });
  it('offers Nudge once the room is ready and a partner is in the house', async () => {
    render(<RoomView />);
    expect(await screen.findByRole('button', { name: 'Nudge' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Edit room' })).toBeInTheDocument();
  });

  it('hides Nudge while editing the room, and brings it back afterwards', async () => {
    render(<RoomView />);
    await screen.findByRole('button', { name: 'Nudge' });
    act(() => useEdit.setState({ editing: true }));
    expect(screen.queryByRole('button', { name: 'Nudge' })).not.toBeInTheDocument();
    act(() => useEdit.setState({ editing: false }));
    expect(screen.getByRole('button', { name: 'Nudge' })).toBeInTheDocument();
  });

  it('does not offer Nudge when nobody else has joined the house', async () => {
    const { profile } = componentHome();
    useSession.setState({ members: [profile] });
    render(<RoomView />);
    await screen.findByRole('button', { name: 'Edit room' });
    await waitFor(() =>
      expect(screen.queryByRole('status', { name: 'Loading your room' })).not.toBeInTheDocument(),
    );
    expect(screen.queryByRole('button', { name: 'Nudge' })).not.toBeInTheDocument();
  });

  it('names the partner in the menu', async () => {
    render(<RoomView />);
    (await screen.findByRole('button', { name: 'Nudge' })).click();
    expect(await screen.findByRole('dialog', { name: 'Nudge Ben' })).toBeInTheDocument();
  });
});
