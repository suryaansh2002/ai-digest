import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useAreas } from '../src/data/areas';
import { useLive } from '../src/data/live';
import { bus } from '../src/game/bus';
import { useEdit } from '../src/features/decorate/editStore';
import { PartnerActions } from '../src/features/room/PartnerActions';
import {
  hidePartnerActions,
  showPartnerActions,
  usePartnerUi,
} from '../src/features/room/partnerUi';

const partner = {
  user_id: 'partner',
  display_name: 'Ben',
  character_key: 'char_01',
  accent_color: '#fff',
};

beforeEach(() => {
  useAreas.setState({ viewEpoch: 'visit-1' });
  useLive.setState({ partner });
  useEdit.setState({ editing: false });
  hidePartnerActions();
});
afterEach(() => {
  vi.useRealTimers();
  hidePartnerActions();
});

describe('waving to your partner (#112)', () => {
  it('shows nothing until you tap your partner in the room', () => {
    const { container } = render(<PartnerActions partnerName="Ben" />);
    expect(container).toBeEmptyDOMElement();
  });

  it('offers a labelled Wave, sends it for this view and goes away', async () => {
    const user = userEvent.setup();
    const sent: unknown[] = [];
    const off = bus.on('requestWave', (payload) => sent.push(payload));
    render(<PartnerActions partnerName="Ben" />);
    act(() => showPartnerActions('visit-1'));
    const wave = screen.getByRole('button', { name: 'Wave to Ben' });
    await user.click(wave);
    expect(sent).toEqual([{ epoch: 'visit-1' }]);
    expect(usePartnerUi.getState().actionViewEpoch).toBeNull();
    expect(screen.queryByRole('group', { name: 'Ben actions' })).not.toBeInTheDocument();
    off();
  });

  it.each([
    ['another visit or room replaces the view', () => useAreas.setState({ viewEpoch: 'visit-2' })],
    ['your partner leaves', () => useLive.setState({ partner: null })],
    ['you start editing', () => useEdit.setState({ editing: true })],
  ])('is gone when %s, and cannot come back by itself', (_name, change) => {
    render(<PartnerActions partnerName="Ben" />);
    act(() => showPartnerActions('visit-1'));
    expect(screen.getByRole('button', { name: 'Wave to Ben' })).toBeInTheDocument();
    act(() => void change());
    expect(screen.queryByRole('button', { name: 'Wave to Ben' })).not.toBeInTheDocument();
    expect(usePartnerUi.getState().actionViewEpoch).toBeNull();
  });

  it('puts itself away after a few seconds so nothing is left to dismiss', () => {
    vi.useFakeTimers();
    render(<PartnerActions partnerName="Ben" />);
    act(() => showPartnerActions('visit-1'));
    expect(screen.getByRole('button', { name: 'Wave to Ben' })).toBeInTheDocument();
    act(() => void vi.advanceTimersByTime(6100));
    expect(screen.queryByRole('button', { name: 'Wave to Ben' })).not.toBeInTheDocument();
  });
});
