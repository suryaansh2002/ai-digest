import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../src/data/api', () => ({ apiFetch: vi.fn() }));

beforeEach(() => {
  vi.resetModules();
  vi.stubEnv('VITE_VAPID_PUBLIC_KEY', 'B' + 'A'.repeat(86));
});

async function browser({
  ios = false,
  installed = false,
  permission = 'granted',
  existing = true,
}: {
  ios?: boolean;
  installed?: boolean;
  permission?: NotificationPermission;
  existing?: boolean;
} = {}) {
  const subscription = {
    toJSON: () => ({
      endpoint: 'https://push.example.test/device',
      keys: { p256dh: 'test-key', auth: 'test-auth' },
    }),
    unsubscribe: vi.fn().mockResolvedValue(true),
  };
  const pushManager = {
    getSubscription: vi.fn().mockResolvedValue(existing ? subscription : null),
    subscribe: vi.fn().mockResolvedValue(subscription),
  };
  const notification = { permission, requestPermission: vi.fn().mockResolvedValue(permission) };
  const registration = { pushManager };
  vi.stubGlobal('navigator', {
    userAgent: ios ? 'iPhone' : 'Chrome',
    serviceWorker: {
      getRegistration: vi.fn().mockResolvedValue(registration),
      ready: Promise.resolve(registration),
    },
  });
  vi.stubGlobal('window', {
    PushManager: class {},
    Notification: notification,
    matchMedia: () => ({ matches: installed }),
  });
  vi.stubGlobal('Notification', notification);
  const push = await import('../src/lib/push');
  const { apiFetch } = await import('../src/data/api');
  vi.mocked(apiFetch).mockResolvedValue(new Response(null, { status: 204 }));
  return { push, apiFetch: vi.mocked(apiFetch), pushManager, subscription, notification };
}

describe('browser notification subscriptions', () => {
  it.each([
    [{ permission: 'denied' as const }, 'denied'],
    [{ existing: false }, 'off'],
    [{}, 'on'],
    [{ ios: true }, 'needs-install'],
    [{ ios: true, installed: true }, 'on'],
  ])('reports the device state for %j', async (options, state) => {
    const { push } = await browser(options);
    expect(await push.getPushState()).toBe(state);
  });

  it('reports missing server configuration without requesting permission', async () => {
    vi.stubEnv('VITE_VAPID_PUBLIC_KEY', '');
    const { push, notification } = await browser();
    expect(await push.getPushState()).toBe('unavailable');
    await expect(push.enablePush()).rejects.toThrow('not set up');
    expect(notification.requestPermission).not.toHaveBeenCalled();
  });

  it('does not subscribe when the user denies permission', async () => {
    const { push, pushManager, apiFetch } = await browser({
      permission: 'denied',
      existing: false,
    });
    await expect(push.enablePush()).rejects.toThrow('blocked');
    expect(pushManager.subscribe).not.toHaveBeenCalled();
    expect(apiFetch).not.toHaveBeenCalled();
  });

  it('subscribes with the public VAPID key and registers the browser keys with the server', async () => {
    const { push, pushManager, apiFetch } = await browser({ existing: false });
    await push.enablePush();
    expect(pushManager.subscribe).toHaveBeenCalledWith({
      userVisibleOnly: true,
      applicationServerKey: expect.any(Uint8Array),
    });
    expect(apiFetch).toHaveBeenCalledWith(
      '/v1/push/subscribe',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          endpoint: 'https://push.example.test/device',
          keys: { p256dh: 'test-key', auth: 'test-auth' },
        }),
      }),
    );
  });

  it('unsubscribes the browser if the server refuses registration', async () => {
    const { push, apiFetch, subscription } = await browser();
    apiFetch.mockResolvedValue(new Response('error', { status: 503 }));
    await expect(push.enablePush()).rejects.toThrow("Couldn't reach the server");
    expect(subscription.unsubscribe).toHaveBeenCalledOnce();
  });

  // REG-003 (fixed): see docs/TESTING_DEFECTS.md.
  it('[REG-003] cleans up the browser subscription if registration fails with a network error', async () => {
    const { push, apiFetch, subscription } = await browser();
    const networkError = new TypeError('offline');
    apiFetch.mockRejectedValue(networkError);
    // The user sees the friendly message, never the raw "Failed to fetch"; the cause stays attached.
    const error = await push.enablePush().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(Error);
    expect((error as Error).message).toBe("Couldn't reach the server. Try again in a moment.");
    expect((error as Error).cause).toBe(networkError);
    expect(subscription.unsubscribe).toHaveBeenCalledOnce();
  });

  it('turns notifications off locally even if the server is unreachable', async () => {
    const { push, apiFetch, subscription } = await browser();
    apiFetch.mockRejectedValue(new TypeError('offline'));
    await push.disablePush();
    expect(subscription.unsubscribe).toHaveBeenCalledOnce();
  });

  it('does not call the server when there is no subscription to remove', async () => {
    const { push, apiFetch } = await browser({ existing: false });
    await push.disablePush();
    expect(apiFetch).not.toHaveBeenCalled();
  });
});
