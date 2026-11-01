import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, beforeEach, vi } from 'vitest';

function clearBrowserState() {
  localStorage.clear();
  sessionStorage.clear();
  document.body.replaceChildren();
  document.documentElement.removeAttribute('data-motion');
}

beforeEach(() => {
  // Vitest globals are disabled, so RTL's automatic environment hooks do not run.
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  clearBrowserState();
});
afterEach(() => {
  cleanup(); // Unmount effects/subscriptions before common.ts resets the stores.
  clearBrowserState();
});
