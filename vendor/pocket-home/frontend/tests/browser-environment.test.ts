import { describe, expect, it } from 'vitest';
import { browserEnvironment } from '../scripts/browser-environment';

function owned() {
  return {
    POCKET_E2E_PROJECT: 'pocket-test-012345abcdef',
    POCKET_E2E_APP_URL: 'http://127.0.0.1:55111',
    POCKET_E2E_PRODUCTION_URL: 'http://127.0.0.1:55112',
    POCKET_E2E_CONTROL_URL: 'http://127.0.0.1:55113',
    VITE_SUPABASE_URL: 'http://127.0.0.1:55114',
    POCKET_E2E_CONTROL_TOKEN: 'synthetic-control-token-for-one-disposable-run',
  };
}

describe('browser environment guard', () => {
  it("accepts the coordinator's independent loopback endpoints", () => {
    expect(browserEnvironment(owned()).appURL).toBe('http://127.0.0.1:55111');
  });
  it.each([
    { VITE_SUPABASE_URL: 'https://example.supabase.co' },
    { POCKET_E2E_PROJECT: 'another-project' },
    { POCKET_E2E_APP_URL: 'http://localhost:55111' },
    { POCKET_E2E_CONTROL_URL: 'http://127.0.0.1:55111' },
    { POCKET_E2E_PRODUCTION_URL: 'http://127.0.0.1:55112/somewhere' },
    { POCKET_E2E_CONTROL_TOKEN: '' },
  ])('rejects unsafe or incomplete configuration: %j', (override) => {
    expect(() => browserEnvironment({ ...owned(), ...override })).toThrow();
  });
});
