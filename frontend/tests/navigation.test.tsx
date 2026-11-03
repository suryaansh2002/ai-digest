import { act, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../src/app/App';
import * as session from '../src/data/session';
import { openTab } from '../src/lib/navigation';
import { componentHome } from './support/components';

vi.mock('../src/features/room/RoomView', () => ({ RoomView: () => <p>Room canvas boundary</p> }));
vi.mock('../src/data/RealtimeBridge', () => ({ RealtimeBridge: () => null }));
vi.mock('../src/ui/UpdateBanner', () => ({ UpdateBanner: () => null }));
vi.mock('../src/features/quests/QuestsPage', () => ({ QuestsPage: () => <p>Quests screen</p> }));
vi.mock('../src/features/quests/FeedPage', () => ({ FeedPage: () => <p>Feed screen</p> }));

beforeEach(() => {
  componentHome();
  vi.spyOn(session, 'startSession').mockImplementation(() => undefined);
  window.history.replaceState(null, '', '/');
});

describe('asking the app shell for another tab', () => {
  it('switches to the requested tab', () => {
    render(<App />);
    expect(screen.getByText('Room canvas boundary')).toBeInTheDocument();
    act(() => openTab('quests'));
    expect(screen.getByText('Quests screen')).toBeInTheDocument();
    act(() => openTab('feed'));
    expect(screen.getByText('Feed screen')).toBeInTheDocument();
  });

  it('ignores a tab that does not exist and stays where it is', () => {
    render(<App />);
    act(() => openTab('nowhere'));
    expect(screen.getByText('Room canvas boundary')).toBeInTheDocument();
  });

  it('stops listening once the app is gone', () => {
    const view = render(<App />);
    view.unmount();
    expect(() => openTab('quests')).not.toThrow();
  });
});
