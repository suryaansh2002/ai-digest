import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiFetch } from '../src/data/api';
import { supabase } from '../src/data/supabase';
import { makeAuthSession } from './fixtures/auth';

beforeEach(() => {
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: null }, error: null });
});

describe('optional server HTTP client', () => {
  it('attaches the signed-in token and preserves caller headers, method and body', async () => {
    vi.mocked(supabase.auth.getSession).mockResolvedValue({
      data: { session: makeAuthSession() },
      error: null,
    });
    vi.mocked(fetch).mockResolvedValue(new Response(null, { status: 204 }));
    const original = new Headers({ 'Content-Type': 'application/json' });
    const result = await apiFetch('/v1/push/subscribe', {
      method: 'POST',
      headers: original,
      body: '{}',
    });
    const [url, init] = vi.mocked(fetch).mock.calls[0];
    expect(url).toBe('http://127.0.0.1:8000/v1/push/subscribe');
    expect(init?.method).toBe('POST');
    expect(init?.body).toBe('{}');
    expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer test-access-token');
    expect(new Headers(init?.headers).get('Content-Type')).toBe('application/json');
    expect(original.has('Authorization')).toBe(false);
    expect(result.status).toBe(204);
  });

  it('allows anonymous health checks without inventing a bearer token', async () => {
    vi.mocked(fetch).mockResolvedValue(new Response('{}'));
    await apiFetch('/health');
    expect(new Headers(vi.mocked(fetch).mock.calls[0][1]?.headers).has('Authorization')).toBe(
      false,
    );
  });

  it('retries a network failure once and returns the second response', async () => {
    const response = new Response('ok');
    vi.mocked(fetch)
      .mockRejectedValueOnce(new TypeError('offline'))
      .mockResolvedValueOnce(response);
    expect(await apiFetch('/health')).toBe(response);
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it('propagates the second failure without retrying indefinitely', async () => {
    vi.mocked(fetch).mockRejectedValue(new TypeError('offline'));
    await expect(apiFetch('/health')).rejects.toThrow('offline');
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it.each([401, 422, 503])(
    'returns HTTP %s to the caller without a network retry',
    async (status) => {
      vi.mocked(fetch).mockResolvedValue(new Response('error', { status }));
      expect((await apiFetch('/health')).status).toBe(status);
      expect(fetch).toHaveBeenCalledTimes(1);
    },
  );

  it('aborts each attempt after eight seconds and uses a fresh signal for the retry', async () => {
    vi.useFakeTimers();
    const signals: AbortSignal[] = [];
    vi.mocked(fetch).mockImplementation(
      (_url, init) =>
        new Promise((_resolve, reject) => {
          const signal = init?.signal;
          if (!signal) throw new Error('Missing timeout signal');
          signals.push(signal);
          signal.addEventListener(
            'abort',
            () => reject(new DOMException('timeout', 'AbortError')),
            { once: true },
          );
        }),
    );
    const request = apiFetch('/health');
    const rejection = expect(request).rejects.toMatchObject({ name: 'AbortError' });
    await vi.advanceTimersByTimeAsync(7999);
    expect(signals).toHaveLength(1);
    expect(signals[0].aborted).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    expect(signals).toHaveLength(2);
    expect(signals[0].aborted).toBe(true);
    expect(signals[1]).not.toBe(signals[0]);
    await vi.advanceTimersByTimeAsync(8000);
    await rejection;
    expect(vi.getTimerCount()).toBe(0);
  });

  it('clears the timeout after a successful response', async () => {
    vi.useFakeTimers();
    vi.mocked(fetch).mockResolvedValue(new Response('ok'));
    await apiFetch('/health');
    expect(vi.getTimerCount()).toBe(0);
  });
});
