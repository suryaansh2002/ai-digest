import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { NUDGES, sendNudge } from '../src/data/nudge';
import * as feedback from '../src/features/decorate/editStore';
import { NudgeButton } from '../src/features/room/NudgeButton';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';

beforeEach(() => {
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
    expect(NUDGES.map((n) => n.kind)).toEqual(['thinking', 'miss', 'hug', 'cheer']);
  });
});

describe('nudge menu', () => {
  it('opens the presets, sends one, confirms and closes', async () => {
    const user = userEvent.setup();
    const calls = mockHttp(() => jsonResponse({ sent: 1 }));
    render(<NudgeButton partnerName="Ben" />);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Nudge' }));
    expect(screen.getByRole('dialog', { name: 'Nudge Ben' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Miss you' }));
    expect(calls[0].body).toEqual({ kind: 'miss' });
    expect(feedback.toast).toHaveBeenCalledWith('Sent to Ben');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('keeps the menu open and says so when the server cannot be reached', async () => {
    const user = userEvent.setup();
    mockHttp(() => apiError('down', 502));
    render(<NudgeButton partnerName="Ben" />);
    await user.click(screen.getByRole('button', { name: 'Nudge' }));
    await user.click(screen.getByRole('button', { name: 'Sending a hug' }));
    expect(feedback.toast).toHaveBeenCalledWith("Couldn't send that. Try again in a moment.");
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('ignores a second tap while the first is still sending', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    const calls = mockHttp(() => pending.promise);
    render(<NudgeButton partnerName="Ben" />);
    await user.click(screen.getByRole('button', { name: 'Nudge' }));
    await user.click(screen.getByRole('button', { name: 'Miss you' }));
    expect(screen.getByRole('button', { name: 'Sending a hug' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Sending a hug' }));
    expect(calls).toHaveLength(1);
    await act(async () => pending.resolve(jsonResponse({ sent: 1 })));
  });

  it('is disabled while offline', async () => {
    useOnline.setState({ online: false });
    render(<NudgeButton partnerName="Ben" />);
    expect(screen.getByRole('button', { name: 'Nudge' })).toBeDisabled();
  });
});
