import { act, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ErrorBoundary } from '../src/ui/ErrorBoundary';
import { CoinCounter } from '../src/ui/CoinCounter';
import { Toaster } from '../src/ui/Toaster';
import { toast } from '../src/features/decorate/editStore';
import * as sound from '../src/lib/sound';

describe('UI recovery and feedback', () => {
  it('keeps healthy children visible through the error boundary', () => {
    render(
      <ErrorBoundary>
        <p>Your home</p>
      </ErrorBoundary>,
    );
    expect(screen.getByText('Your home')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Reload' })).not.toBeInTheDocument();
  });

  it('replaces a crashed component with a recovery screen and records the error', () => {
    const failure = new Error('Intentional component failure');
    const logged = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    function Crashed(): never {
      throw failure;
    }
    render(
      <ErrorBoundary>
        <Crashed />
      </ErrorBoundary>,
    );
    expect(screen.getByRole('heading', { name: 'Something went wrong' })).toBeInTheDocument();
    expect(screen.getByText('Your home is safe. Reload to try again.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reload' })).toBeEnabled();
    expect(logged).toHaveBeenCalledWith('App crashed', failure, expect.any(String));
  });

  it('announces a toast, replaces it and gives the newer message its full lifetime', () => {
    vi.useFakeTimers();
    render(<Toaster />);
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    act(() => toast('First message'));
    expect(screen.getByRole('status')).toHaveTextContent('First message');
    act(() => {
      vi.advanceTimersByTime(2999);
      toast('Newer message');
    });
    act(() => vi.advanceTimersByTime(1));
    expect(screen.getByRole('status')).toHaveTextContent('Newer message');
    act(() => vi.advanceTimersByTime(2999));
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    expect(vi.getTimerCount()).toBe(0);
  });

  it('announces earned coins, clears the animation and never treats spending as a gain', () => {
    vi.useFakeTimers();
    vi.spyOn(sound, 'playSound').mockImplementation(() => undefined);
    const view = render(<CoinCounter coins={200} streak={1} />);
    view.rerender(<CoinCounter coins={210} streak={1} />);
    expect(screen.getByText('+10')).toHaveAttribute('aria-live', 'polite');
    expect(sound.playSound).toHaveBeenCalledExactlyOnceWith('coin');
    act(() => vi.advanceTimersByTime(1600));
    expect(screen.queryByText('+10')).not.toBeInTheDocument();
    view.rerender(<CoinCounter coins={195} streak={1} />);
    expect(sound.playSound).toHaveBeenCalledTimes(1);
    view.unmount();
    expect(vi.getTimerCount()).toBe(0);
  });
});
