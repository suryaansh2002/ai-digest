import { act, createElement } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useAfterDelay } from '../src/lib/useAfterDelay';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let root: Root;
function Probe({ active }: { active: boolean }) {
  return createElement('span', null, String(useAfterDelay(active, 2000)));
}
const seen = () => document.body.textContent === 'true';
const show = (active: boolean) => act(() => root.render(createElement(Probe, { active })));
const wait = (ms: number) => act(() => void vi.advanceTimersByTime(ms));

beforeEach(() => {
  vi.useFakeTimers();
  root = createRoot(document.body.appendChild(document.createElement('div')));
});
afterEach(() => {
  act(() => root.unmount());
  vi.useRealTimers();
});

describe('useAfterDelay', () => {
  it('turns on only after staying active for the whole delay', () => {
    show(true);
    wait(1999);
    expect(seen()).toBe(false);
    wait(1);
    expect(seen()).toBe(true);
  });

  it('turns off immediately when it stops being active', () => {
    show(true);
    wait(2000);
    expect(seen()).toBe(true);
    show(false);
    expect(seen()).toBe(false);
  });

  it('never turns on for a blip shorter than the delay, even if it repeats', () => {
    for (let i = 0; i < 3; i++) {
      show(true);
      wait(1500);
      show(false);
      wait(1500);
      expect(seen()).toBe(false);
    }
  });

  it('starts the delay again after a break', () => {
    show(true);
    wait(1500);
    show(false);
    show(true);
    wait(1500);
    expect(seen()).toBe(false);
    wait(500);
    expect(seen()).toBe(true);
  });
});
