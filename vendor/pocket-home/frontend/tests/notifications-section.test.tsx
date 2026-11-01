import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { NotificationsSection } from '../src/features/settings/NotificationsSection';
import * as push from '../src/lib/push';
import { useOnline } from '../src/lib/online';
import { componentHome } from './support/components';
import { deferred } from './support/http';

beforeEach(() => {
  componentHome();
  vi.spyOn(push, 'getPushState').mockResolvedValue('off');
  vi.spyOn(push, 'enablePush').mockResolvedValue(undefined);
  vi.spyOn(push, 'disablePush').mockResolvedValue(undefined);
});

describe('notification settings component', () => {
  it.each([
    ['unavailable', 'Notifications are not set up on this server yet.'],
    ['unsupported', "This browser can't show notifications."],
    ['needs-install', 'On iPhone, notifications only work in the installed app.'],
    ['denied', 'Notifications are blocked for this app.'],
  ] as const)(
    'explains the %s state without offering an unusable toggle',
    async (state, message) => {
      vi.mocked(push.getPushState).mockResolvedValue(state);
      render(<NotificationsSection />);
      expect(await screen.findByText((text) => text.startsWith(message))).toBeInTheDocument();
      expect(screen.queryByRole('button')).not.toBeInTheDocument();
    },
  );

  it('waits for native state detection before showing a toggle', async () => {
    const pending = deferred<push.PushState>();
    vi.mocked(push.getPushState).mockReturnValue(pending.promise);
    render(<NotificationsSection />);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    await act(async () => pending.resolve('off'));
    expect(screen.getByRole('button', { name: 'Turn notifications on' })).toBeEnabled();
  });

  it.each([
    ['off', 'on', 'Turn notifications on', 'Turn notifications off'],
    ['on', 'off', 'Turn notifications off', 'Turn notifications on'],
  ] as const)(
    'changes native notification state from %s to %s',
    async (initial, next, label, nextLabel) => {
      const user = userEvent.setup();
      vi.mocked(push.getPushState).mockResolvedValueOnce(initial).mockResolvedValue(next);
      render(<NotificationsSection />);
      await user.click(await screen.findByRole('button', { name: label }));
      expect(screen.getByRole('button', { name: nextLabel })).toBeEnabled();
      expect(initial === 'off' ? push.enablePush : push.disablePush).toHaveBeenCalledOnce();
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    },
  );

  it('blocks duplicate permission requests while native setup is pending', async () => {
    const user = userEvent.setup();
    const pending = deferred<void>();
    vi.mocked(push.enablePush).mockReturnValue(pending.promise);
    render(<NotificationsSection />);
    const toggle = await screen.findByRole('button', { name: 'Turn notifications on' });
    await user.click(toggle);
    expect(toggle).toBeDisabled();
    await user.click(toggle);
    expect(push.enablePush).toHaveBeenCalledOnce();
    await act(async () => pending.resolve());
    expect(toggle).toBeEnabled();
  });

  it('exposes a native failure and permits a corrected retry', async () => {
    const user = userEvent.setup();
    vi.mocked(push.enablePush).mockRejectedValueOnce(new Error('Permission was refused'));
    render(<NotificationsSection />);
    await user.click(await screen.findByRole('button', { name: 'Turn notifications on' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Permission was refused');
    expect(screen.getByRole('button', { name: 'Turn notifications on' })).toBeEnabled();
    await user.click(screen.getByRole('button', { name: 'Turn notifications on' }));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('disables the toggle offline and restores it when the connection returns', async () => {
    const user = userEvent.setup();
    useOnline.setState({ online: false });
    render(<NotificationsSection />);
    const toggle = await screen.findByRole('button', { name: 'Turn notifications on' });
    expect(toggle).toBeDisabled();
    await user.click(toggle);
    expect(push.enablePush).not.toHaveBeenCalled();
    act(() => useOnline.setState({ online: true }));
    expect(toggle).toBeEnabled();
  });
});
