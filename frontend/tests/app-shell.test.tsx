import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest';
import { App } from '../src/app/App';
import * as session from '../src/data/session';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { seedModernStyles } from './fixtures/styles';
import { chooseAreaStyle, useAreaStyles } from '../src/data/areaStyles';

// Canvas, realtime transport and service-worker registration are browser boundaries.
// Feature pages, stores and the application shell remain real components.
vi.mock('../src/features/room/RoomView', () => ({ RoomView: () => <p>Room canvas boundary</p> }));
vi.mock('../src/data/RealtimeBridge', () => ({ RealtimeBridge: () => null }));
vi.mock('../src/ui/UpdateBanner', () => ({ UpdateBanner: () => null }));

beforeEach(() => {
  componentHome();
  vi.spyOn(session, 'startSession').mockImplementation(() => undefined);
  window.history.replaceState(null, '', '/');
});
afterEach(() => window.history.replaceState(null, '', '/'));

describe('application shell', () => {
  it('retains the style flow between Room and Shop, and discards it on another tab', async () => {
    const user = userEvent.setup();
    seedModernStyles();
    render(<App />);
    act(() => {
      chooseAreaStyle({ wall_key: 'wall_mint' });
    });
    await user.click(screen.getByRole('button', { name: 'Shop' }));
    expect(useAreaStyles.getState().draft).not.toBeNull();
    expect(screen.getByRole('region', { name: 'Style preview' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Try in room' }));
    expect(useAreaStyles.getState().draft).not.toBeNull();
    await user.click(screen.getByRole('button', { name: 'Feed' }));
    expect(useAreaStyles.getState().draft).toBeNull();
  });

  it('shows loading without exposing ready-state controls', () => {
    session.useSession.setState({ status: 'loading' });
    render(<App />);
    expect(screen.getByText('Loading...')).toBeInTheDocument();
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
  });

  it('routes signed-out and unpaired sessions to their actual forms', () => {
    session.useSession.setState({ status: 'signedOut' });
    const view = render(<App />);
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument();
    act(() => session.useSession.setState({ status: 'noRoom' }));
    expect(screen.getByRole('button', { name: 'Join room' })).toBeInTheDocument();
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
    view.unmount();
    expect(session.startSession).toHaveBeenCalledOnce();
  });

  it('shows saved-copy status offline and removes the banner after reconnecting', () => {
    useOnline.setState({ online: false });
    session.useSession.setState({ fromSnapshot: true });
    render(<App />);
    expect(screen.getByRole('status')).toHaveTextContent(
      "You're offline. Showing your last saved copy.",
    );
    act(() => window.dispatchEvent(new Event('online')));
    expect(screen.getByRole('status')).toHaveTextContent('Showing your saved house');
    act(() => session.useSession.setState({ fromSnapshot: false }));
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Main' })).toBeInTheDocument();
  });

  it('opens a valid URL tab and updates current navigation when switching pages', async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, '', '/?tab=shop');
    render(<App />);
    expect(screen.getByRole('heading', { name: 'Shop' })).toBeInTheDocument();
    const nav = within(screen.getByRole('navigation', { name: 'Main' }));
    expect(nav.getByRole('button', { name: 'Shop' })).toHaveAttribute('aria-current', 'page');
    await user.click(nav.getByRole('button', { name: 'Quests' }));
    expect(screen.getByRole('heading', { name: 'Quests' })).toBeInTheDocument();
    expect(nav.getByRole('button', { name: 'Quests' })).toHaveAttribute('aria-current', 'page');
    expect(nav.getByRole('button', { name: 'Shop' })).not.toHaveAttribute('aria-current');
  });

  it('falls back to the room for an invalid URL tab', () => {
    window.history.replaceState(null, '', '/?tab=untrusted');
    render(<App />);
    expect(screen.getByText('Room canvas boundary')).toBeInTheDocument();
    expect(
      within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', {
        name: 'Room',
      }),
    ).toHaveAttribute('aria-current', 'page');
  });

  it('handles validated notification navigation messages and removes its listener on unmount', () => {
    const messages = new EventTarget();
    const original = Object.getOwnPropertyDescriptor(navigator, 'serviceWorker');
    Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: messages });
    onTestFinished(() => {
      if (original) Object.defineProperty(navigator, 'serviceWorker', original);
      else Reflect.deleteProperty(navigator, 'serviceWorker');
    });
    const remove = vi.spyOn(messages, 'removeEventListener');
    const view = render(<App />);
    act(() =>
      messages.dispatchEvent(
        new MessageEvent('message', { data: { type: 'open-tab', tab: 'feed' } }),
      ),
    );
    expect(screen.getByRole('heading', { name: 'Feed' })).toBeInTheDocument();
    act(() =>
      messages.dispatchEvent(
        new MessageEvent('message', { data: { type: 'open-tab', tab: 'untrusted' } }),
      ),
    );
    expect(screen.getByRole('heading', { name: 'Feed' })).toBeInTheDocument();
    view.unmount();
    expect(remove).toHaveBeenCalledWith('message', expect.any(Function));
    expect(session.startSession).toHaveBeenCalledOnce();
  });
});
