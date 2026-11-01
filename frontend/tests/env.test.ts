import { describe, expect, it, vi } from 'vitest';

describe('env', () => {
  it('defaults the room timezone when it is not configured', async () => {
    vi.stubEnv('VITE_ROOM_TIMEZONE', undefined);
    vi.resetModules();
    const { env } = await import('../src/lib/env');
    expect(env.roomTimezone).toBe('Asia/Singapore');
  });
});
