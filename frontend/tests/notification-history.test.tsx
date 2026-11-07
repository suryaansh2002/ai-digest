import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import * as history from '../src/data/notificationHistory';
import {
  HISTORY_PAGE,
  describeHistory,
  groupByDay,
  type HistoryRow,
} from '../src/data/notificationHistory';
import { NotificationHistory } from '../src/features/settings/NotificationHistory';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';

const ME = '00000000-0000-4000-8000-000000000001';
let n = 0;
const row = (over: Partial<HistoryRow> = {}): HistoryRow => ({
  id: `row-${++n}`,
  created_at: '2026-10-31T10:00:00Z',
  recipient_id: ME,
  sender_id: '00000000-0000-4000-8000-000000000003',
  kind: 'nudge',
  key: 'miss',
  title: 'Pocket Home',
  body: 'Ben misses you.',
  status: 'sent',
  ...over,
});

describe('describing a stored notification for the person looking at it', () => {
  it('shows a received nudge as the message itself, from the partner', () => {
    const entry = describeHistory(row(), ME, 'Ben');
    expect(entry).toMatchObject({
      direction: 'received',
      heading: 'Ben misses you.',
      detail: 'From Ben',
      nudge: 'miss',
      label: 'Nudge',
      note: null,
    });
  });

  it('shows what you sent with the preset name, the person and how it went', () => {
    const sent = row({ recipient_id: 'p', sender_id: ME, body: 'Ada misses you.' });
    expect(describeHistory(sent, ME, 'Ben')).toMatchObject({
      direction: 'sent',
      heading: 'You sent “Miss you”',
      detail: 'To Ben',
      note: 'Delivered to their phone',
      problem: false,
    });
    const off = describeHistory({ ...sent, status: 'no_subscription' }, ME, 'Ben');
    expect(off.problem).toBe(true);
    expect(off.note).toMatch(/notifications off/);
    expect(describeHistory({ ...sent, status: 'failed' }, ME, 'Ben').note).toMatch(/Couldn't/);
  });

  it('labels app messages and tolerates kinds this app version does not know', () => {
    const reminder = describeHistory(
      row({
        sender_id: null,
        kind: 'daily-reminder',
        key: null,
        title: "Today's quest is waiting",
        body: 'Take a photo.',
      }),
      ME,
      'Ben',
    );
    expect(reminder).toMatchObject({
      direction: 'received',
      label: 'Reminder',
      heading: "Today's quest is waiting",
      detail: 'Take a photo. · From Pocket Home',
    });
    const odd = describeHistory(
      row({ kind: 'future-thing', key: 'x', title: '', body: 'Hello' }),
      ME,
      'Ben',
    );
    expect(odd).toMatchObject({ label: 'Message', heading: 'Hello', nudge: null });
  });

  it('groups by day in the given time zone, keeping order', () => {
    const entries = ['2026-10-31T10:00:00Z', '2026-10-31T09:00:00Z', '2026-10-30T23:00:00Z'].map(
      (at) => describeHistory(row({ created_at: at }), ME, 'Ben'),
    );
    const groups = groupByDay(entries, (iso) => iso.slice(0, 10));
    expect(groups.map((g) => [g.day, g.entries.length])).toEqual([
      ['2026-10-31', 2],
      ['2026-10-30', 1],
    ]);
  });
});

describe('the notification history screen', () => {
  beforeEach(() => {
    componentHome();
    vi.restoreAllMocks();
    componentHome();
  });

  it('lists what was sent and received under Today and Yesterday', async () => {
    vi.spyOn(history, 'loadHistory').mockResolvedValue([
      row({ body: 'Ben misses you.' }),
      row({
        sender_id: ME,
        recipient_id: 'p',
        body: 'Ada sent you a hug.',
        key: 'hug',
        created_at: '2026-10-30T20:00:00Z',
      }),
    ]);
    render(<NotificationHistory onClose={() => undefined} />);
    expect(await screen.findByRole('region', { name: 'Today' })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Yesterday' })).toBeInTheDocument();
    expect(screen.getByText('Ben misses you.')).toBeInTheDocument();
    const sent = screen.getByRole('region', { name: 'Yesterday' });
    expect(within(sent).getByText('You sent “Hug”')).toBeInTheDocument();
    expect(within(sent).getByText('Delivered to their phone')).toBeInTheDocument();
  });

  it('says so when there is nothing yet', async () => {
    vi.spyOn(history, 'loadHistory').mockResolvedValue([]);
    render(<NotificationHistory onClose={() => undefined} />);
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Show older' })).toBeNull();
  });

  it('offers a retry when it cannot load, and recovers', async () => {
    const load = vi.spyOn(history, 'loadHistory').mockRejectedValueOnce(new Error('down'));
    render(<NotificationHistory onClose={() => undefined} />);
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't load your history.");
    load.mockResolvedValue([row()]);
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Ben misses you.')).toBeInTheDocument();
  });

  it('disables retrying while offline', async () => {
    useOnline.setState({ online: false });
    vi.spyOn(history, 'loadHistory').mockRejectedValue(new Error('offline'));
    render(<NotificationHistory onClose={() => undefined} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('offline');
    expect(screen.getByRole('button', { name: 'Try again' })).toBeDisabled();
  });

  it('pages back through older messages without repeating any', async () => {
    const first = Array.from({ length: HISTORY_PAGE }, (_, i) =>
      row({
        id: `a${i}`,
        body: `Message ${i}`,
        created_at: `2026-10-31T10:${String(59 - i).padStart(2, '0')}:00Z`,
      }),
    );
    const older = [
      first[HISTORY_PAGE - 1],
      row({ id: 'older', body: 'An older one', created_at: '2026-10-29T10:00:00Z' }),
    ];
    const load = vi
      .spyOn(history, 'loadHistory')
      .mockResolvedValueOnce(first)
      .mockResolvedValueOnce(older);
    render(<NotificationHistory onClose={() => undefined} />);
    await userEvent.click(await screen.findByRole('button', { name: 'Show older' }));
    expect(load).toHaveBeenLastCalledWith(first[HISTORY_PAGE - 1].created_at);
    expect(await screen.findByText('An older one')).toBeInTheDocument();
    expect(screen.getAllByText(`Message ${HISTORY_PAGE - 1}`)).toHaveLength(1);
    expect(screen.queryByRole('button', { name: 'Show older' })).toBeNull();
  });

  it('goes back to Settings', async () => {
    vi.spyOn(history, 'loadHistory').mockResolvedValue([]);
    const close = vi.fn();
    render(<NotificationHistory onClose={close} />);
    await userEvent.click(await screen.findByRole('button', { name: 'Back' }));
    expect(close).toHaveBeenCalled();
  });
});
