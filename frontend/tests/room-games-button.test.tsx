import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useEdit } from '../src/features/decorate/editStore';
import { GAME_MODULES } from '../src/features/games/registry';
import { RoomView } from '../src/features/room/RoomView';
import { componentHome } from './support/components';
import { jsonResponse, mockHttp } from './support/http';

// Phaser is a browser boundary: replace the game factory, keep RoomView and the games screen real.
vi.mock('../src/game/createGame', () => ({
  createRoomGame: (_host: HTMLElement, options: { onReady: () => void }) => {
    queueMicrotask(options.onReady);
    return {
      destroy: () => undefined,
      fps: () => 60,
      scene: { setThemes: () => undefined, setMe: () => undefined, setViewActive: () => undefined },
    };
  },
}));

const shipped = [...GAME_MODULES];
beforeEach(() => {
  componentHome();
  useEdit.setState({ editing: false });
  Object.defineProperty(document, 'fonts', {
    configurable: true,
    value: { load: () => Promise.resolve([]) },
  });
});
afterEach(() => {
  GAME_MODULES.splice(0, GAME_MODULES.length, ...shipped);
});

describe('Games button', () => {
  it('is not shown when no game is registered', async () => {
    GAME_MODULES.length = 0;
    render(<RoomView />);
    await screen.findByRole('button', { name: 'Edit room' });
    expect(screen.queryByRole('button', { name: 'Games' })).not.toBeInTheDocument();
  });

  it('ships with memory match, tic-tac-toe and word guess registered', () => {
    expect(GAME_MODULES.map((m) => m.key)).toEqual(['memory_match', 'tictactoe', 'word_guess']);
  });

  it('opens the mini-games list from the room', async () => {
    const user = userEvent.setup();
    mockHttp(() => jsonResponse([]));
    render(<RoomView />);
    await user.click(await screen.findByRole('button', { name: 'Games' }));
    expect(screen.getByRole('dialog', { name: 'Mini-games' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Memory match' })).toBeInTheDocument();
  });

  it('is hidden while editing the room', async () => {
    render(<RoomView />);
    await screen.findByRole('button', { name: 'Games' });
    act(() => useEdit.setState({ editing: true }));
    expect(screen.queryByRole('button', { name: 'Games' })).not.toBeInTheDocument();
  });
});
