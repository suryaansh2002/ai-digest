import { describe, expect, it } from 'vitest';
import { urlBase64ToUint8Array } from '../src/lib/push';

describe('push helpers', () => {
  it('decodes a url-safe base64 VAPID key', () => {
    // 65-byte uncompressed P-256 key encodes to 87 url-safe chars (no padding).
    const key = 'B' + 'A'.repeat(86);
    const bytes = urlBase64ToUint8Array(key);
    expect(bytes.length).toBe(65);
    expect(urlBase64ToUint8Array('-_8').toString()).toBe('251,255');
  });
});
