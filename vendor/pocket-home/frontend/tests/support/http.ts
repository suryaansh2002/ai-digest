import { vi } from 'vitest';

export type HttpCall = {
  url: URL;
  method: string;
  headers: Headers;
  body: unknown;
};

/** Intercept HTTP, retaining the actual SDK's query building and response parsing. */
export function mockHttp(handler: (call: HttpCall) => Response | Promise<Response>) {
  const calls: HttpCall[] = [];
  vi.mocked(fetch).mockImplementation(async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    let body: unknown = init.body;
    if (typeof body === 'string' && body.length) {
      try {
        body = JSON.parse(body);
      } catch {
        /* keep non-JSON request bodies */
      }
    }
    const call = {
      url: new URL(url),
      method: init.method ?? 'GET',
      headers: new Headers(init.headers),
      body,
    };
    calls.push(call);
    return handler(call);
  });
  return calls;
}

export function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

export function apiError(message = 'permission denied', status = 403) {
  return jsonResponse({ message, code: 'TEST_ERROR', details: null, hint: null }, status);
}

export function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}
