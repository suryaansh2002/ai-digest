import { create } from 'zustand';
import { describe, expect, it, vi } from 'vitest';
import { env } from '../src/lib/env';

const useExample = create(() => ({ count: 0 }));

describe('unit test environment', () => {
  it('runs logic tests without a DOM', () => {
    expect(typeof window).toBe('undefined');
    expect(typeof document).toBe('undefined');
  });

  it('uses controlled configuration instead of personal credentials', () => {
    expect(env.supabaseUrl).toBe('http://127.0.0.1:54321');
    expect(env.supabaseAnonKey).toBe('test-anon-key');
    expect(env.vapidPublicKey).toBe('');
  });

  it.each([1, 2])('starts with fresh store state (%s)', (count) => {
    expect(useExample.getState().count).toBe(0);
    useExample.setState({ count });
    expect(useExample.getState().count).toBe(count);
  });

  it('rejects unexpected fetches', () => {
    expect(() => fetch('https://example.test')).toThrow('Unexpected fetch');
  });

  it('allows an explicit HTTP mock', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response('ok'));
    expect(await (await fetch('https://example.test')).text()).toBe('ok');
  });
});
