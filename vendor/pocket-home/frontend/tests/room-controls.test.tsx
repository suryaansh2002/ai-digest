import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { bus } from '../src/game/bus';
import { useEdit } from '../src/features/decorate/editStore';
import { GAME_MODULES } from '../src/features/games/registry';
import { RoomControls } from '../src/features/room/RoomControls';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { jsonResponse, mockHttp } from './support/http';

const shipped = [...GAME_MODULES];
beforeEach(() => {
  componentHome();
  useEdit.setState({ editing: false });
});
afterEach(() => GAME_MODULES.splice(0, GAME_MODULES.length, ...shipped));

const dock = () => screen.getByRole('toolbar', { name: 'Room actions' });

describe('the room action dock', () => {
  it('holds Nudge, Games and Edit in one place, with their usual names', () => {
    render(<RoomControls partnerName="Ben" />);
    const buttons = within(dock()).getAllByRole('button');
    expect(buttons.map((b) => b.getAttribute('aria-label'))).toEqual([
      'Nudge',
      'Games',
      'Edit room',
    ]);
    for (const b of buttons) expect(b).toBeEnabled();
  });

  it('uses the quiet style: nothing in the dock is the pink primary button', () => {
    const { container } = render(<RoomControls partnerName="Ben" />);
    expect(container.querySelectorAll('.pixel-btn')).toHaveLength(0);
    expect(container.querySelector('.pixel-dock')).not.toBeNull();
  });

  it('shows only what applies: no Nudge until a partner has joined, no Games when none ship', () => {
    GAME_MODULES.length = 0;
    render(<RoomControls />);
    expect(
      within(dock())
        .getAllByRole('button')
        .map((b) => b.getAttribute('aria-label')),
    ).toEqual(['Edit room']);
  });

  it('opens the nudge menu for your partner', async () => {
    const user = userEvent.setup();
    render(<RoomControls partnerName="Ben" />);
    await user.click(screen.getByRole('button', { name: 'Nudge' }));
    expect(screen.getByRole('dialog', { name: 'Nudge Ben' })).toBeInTheDocument();
  });

  it('opens the mini-games list', async () => {
    const user = userEvent.setup();
    mockHttp(() => jsonResponse([]));
    render(<RoomControls partnerName="Ben" />);
    await user.click(screen.getByRole('button', { name: 'Games' }));
    expect(screen.getByRole('dialog', { name: 'Mini-games' })).toBeInTheDocument();
  });

  it('opens the mini-games list when a card table is tapped in the room', () => {
    mockHttp(() => jsonResponse([]));
    render(<RoomControls partnerName="Ben" />);
    expect(screen.queryByRole('dialog', { name: 'Mini-games' })).not.toBeInTheDocument();
    act(() => bus.emit('launch', { target: 'games' }));
    expect(screen.getByRole('dialog', { name: 'Mini-games' })).toBeInTheDocument();
  });

  it('does nothing for a table tap when no games ship, and stops listening when it goes away', () => {
    GAME_MODULES.length = 0;
    const none = render(<RoomControls partnerName="Ben" />);
    act(() => bus.emit('launch', { target: 'games' }));
    expect(screen.queryByRole('dialog', { name: 'Mini-games' })).not.toBeInTheDocument();
    none.unmount();
    GAME_MODULES.splice(0, GAME_MODULES.length, ...shipped);
    mockHttp(() => jsonResponse([]));
    const view = render(<RoomControls partnerName="Ben" />);
    view.unmount();
    expect(() => act(() => bus.emit('launch', { target: 'games' }))).not.toThrow();
  });

  it('starts editing, and the dock gives way to the edit toolbar', async () => {
    const user = userEvent.setup();
    render(<RoomControls partnerName="Ben" />);
    await user.click(screen.getByRole('button', { name: 'Edit room' }));
    expect(useEdit.getState().editing).toBe(true);
    expect(screen.queryByRole('toolbar', { name: 'Room actions' })).not.toBeInTheDocument();
  });

  it('is hidden while editing and returns afterwards', () => {
    useEdit.setState({ editing: true });
    const view = render(<RoomControls partnerName="Ben" />);
    expect(screen.queryByRole('toolbar')).not.toBeInTheDocument();
    act(() => useEdit.setState({ editing: false }));
    view.rerender(<RoomControls partnerName="Ben" />);
    expect(dock()).toBeInTheDocument();
  });

  it('offline: Nudge and Edit are off with the reason, Games still opens (it plays as practice)', async () => {
    const user = userEvent.setup();
    useOnline.setState({ online: false });
    render(<RoomControls partnerName="Ben" />);
    const edit = screen.getByRole('button', { name: 'Edit room' });
    expect(edit).toBeDisabled();
    expect(edit).toHaveAttribute('title', "You're offline");
    expect(screen.getByRole('button', { name: 'Nudge' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Games' })).toBeEnabled();
    await user.click(edit);
    expect(useEdit.getState().editing).toBe(false);
    act(() => window.dispatchEvent(new Event('online')));
    await user.click(screen.getByRole('button', { name: 'Edit room' }));
    expect(useEdit.getState().editing).toBe(true);
  });

  it('keeps every control at least 44px by relying on the global button size', () => {
    // The sizes are in CSS (not computed in a test browser), so check the building blocks are the dock classes.
    render(<RoomControls partnerName="Ben" />);
    for (const b of within(dock()).getAllByRole('button')) expect(b.className).toBe('dock-btn');
  });
});
