import { describe, expect, it, vi } from 'vitest';
import { createRoot } from 'react-dom/client';
import { act } from 'react';
import { LoadError } from '../src/ui/LoadError';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

describe('LoadError', () => {
  it('shows the message and retries when the button is tapped', async () => {
    const onRetry = vi.fn();
    const host = document.body.appendChild(document.createElement('div'));
    const root = createRoot(host);
    await act(async () =>
      root.render(<LoadError message="Couldn't load your room." onRetry={onRetry} />),
    );
    expect(host.querySelector('[role="alert"]')?.textContent).toBe("Couldn't load your room.");
    await act(async () => host.querySelector('button')!.click());
    expect(onRetry).toHaveBeenCalledOnce();
    await act(async () => root.unmount());
  });

  it('falls back to a default message', async () => {
    const host = document.body.appendChild(document.createElement('div'));
    const root = createRoot(host);
    await act(async () => root.render(<LoadError message={null} onRetry={() => undefined} />));
    expect(host.textContent).toContain("Couldn't load your room.");
    await act(async () => root.unmount());
  });
});
