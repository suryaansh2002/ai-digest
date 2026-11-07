import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { NUDGES, recentNudges, sendNudge } from '../src/data/nudge';
import * as feedback from '../src/features/decorate/editStore';
import { NudgeSheet } from '../src/features/room/NudgeSheet';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

beforeEach(() => {
  localStorage.clear();
  componentHome();
});

describe('sending a nudge', () => {
  it('posts only the preset key to the server', async () => {
    const calls = mockHttp(() => jsonResponse({ sent: 1 }));
    expect(await sendNudge('hug')).toBe(true);
    expect(calls[0].method).toBe('POST');
    expect(calls[0].url.pathname).toBe('/v1/nudge');
    expect(calls[0].body).toEqual({ kind: 'hug' });
  });

  it('reports a refusal or an unreachable server as a plain failure', async () => {
    mockHttp(() => apiError('bad', 502));
    expect(await sendNudge('hug')).toBe(false);
    vi.mocked(fetch).mockRejectedValue(new TypeError('network'));
    expect(await sendNudge('hug')).toBe(false);
  });

  it('offers exactly the presets the server knows', () => {
    expect(NUDGES.map((n) => n.kind)).toEqual([
      'thinking',
      'miss',
      'hug',
      'kiss',
      'love',
      'cheer',
      'water',
      'photo',
      'morning',
      'night',
    ]);
  });

  it('remembers the last three distinct nudges, newest first', async () => {
    mockHttp(() => jsonResponse({ sent: 1 }));
    for (const kind of ['hug', 'kiss', 'hug', 'love', 'night'] as const) await sendNudge(kind);
    expect(recentNudges()).toEqual(['night', 'love', 'hug']);
  });

  it('does not remember a failed nudge, and ignores damaged storage', async () => {
    mockHttp(() => apiError('bad', 502));
    await sendNudge('hug');
    expect(recentNudges()).toEqual([]);
    localStorage.setItem('pocket-home.recent-nudges', '{"not":"a list"}');
    expect(recentNudges()).toEqual([]);
    localStorage.setItem('pocket-home.recent-nudges', '["hug","<script>","kiss"]');
    expect(recentNudges()).toEqual(['hug', 'kiss']);
  });
});

describe('nudge sheet', () => {
  const onClose = vi.fn();
  beforeEach(() => onClose.mockClear());
  const open = (isOpen = true) =>
    render(<NudgeSheet open={isOpen} onClose={onClose} partnerName="Ben" />);

  it('shows nothing while closed, and the presets with your partner name when open', () => {
    const view = open(false);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    view.unmount();
    open();
    expect(screen.getByRole('dialog', { name: 'Nudge Ben' })).toBeInTheDocument();
    for (const n of NUDGES) expect(screen.getByRole('button', { name: n.label })).toBeEnabled();
  });

  it('groups the messages and puts recent ones first', async () => {
    const user = userEvent.setup();
    mockHttp(() => jsonResponse({ sent: 1 }));
    localStorage.setItem('pocket-home.recent-nudges', '["night"]');
    open();
    for (const group of ['Recent', 'Affection', 'Support', 'Through the day'])
      expect(screen.getByRole('region', { name: group })).toBeInTheDocument();
    expect(
      within(screen.getByRole('region', { name: 'Recent' })).getByRole('button', {
        name: 'Goodnight',
      }),
    ).toBeInTheDocument();
    await user.click(
      within(screen.getByRole('region', { name: 'Through the day' })).getByRole('button', {
        name: 'No photo yet?',
      }),
    );
    expect(feedback.toast).toHaveBeenCalledWith('Sent to Ben');
  });

  it('sends one, confirms and closes', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => jsonResponse({ sent: 1 }));
    open();
    await user.click(screen.getByRole('button', { name: 'Miss you' }));
    expect(calls[0].body).toEqual({ kind: 'miss' });
    expect(feedback.toast).toHaveBeenCalledWith('Sent to Ben');
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('stays open and says so when the server cannot be reached', async () => {
    const user = userEvent.setup();
    mockHttp(() => apiError('down', 502));
    open();
    await user.click(screen.getByRole('button', { name: 'Hug' }));
    expect(feedback.toast).toHaveBeenCalledWith("Couldn't send that. Try again in a moment.");
    expect(onClose).not.toHaveBeenCalled();
  });

  it('ignores a second tap while the first is still sending', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    const calls = mockHttp(() => pending.promise);
    open();
    await user.click(screen.getByRole('button', { name: 'Miss you' }));
    expect(screen.getByRole('button', { name: 'Hug' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Hug' }));
    expect(calls).toHaveLength(1);
    await act(async () => pending.resolve(jsonResponse({ sent: 1 })));
  });

  it('shows which nudge is sending and who it is going to, then clears it on failure', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    mockHttp(() => pending.promise);
    open();
    expect(screen.getByRole('status')).toBeEmptyDOMElement();
    await user.click(screen.getByRole('button', { name: 'Miss you' }));
    const sending = screen.getByRole('button', { name: 'Sending…' });
    expect(sending).toBeDisabled();
    expect(sending).toHaveAttribute('aria-busy', 'true');
    expect(sending).toHaveClass('is-sending');
    expect(screen.queryByRole('button', { name: 'Miss you' })).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Sending to Ben…');
    expect(screen.getByRole('button', { name: 'Hug' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Hug' })).not.toHaveAttribute('aria-busy');
    await act(async () => pending.resolve(apiError('down', 502)));
    expect(screen.getByRole('button', { name: 'Miss you' })).toBeEnabled();
    expect(screen.queryByRole('button', { name: 'Sending…' })).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toBeEmptyDOMElement();
    expect(onClose).not.toHaveBeenCalled();
  });

  it('cannot send while offline', () => {
    useOnline.setState({ online: false });
    open();
    for (const n of NUDGES) expect(screen.getByRole('button', { name: n.label })).toBeDisabled();
  });
});
