import { act, renderHook } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { useAudioLifecycle } from '../src/app/useAudioLifecycle';
import { useAreas } from '../src/data/areas';
import { useSession } from '../src/data/session';
import { captureAudioScope } from '../src/lib/sound';
import { componentHome } from './support/components';

describe('app audio scope ownership', () => {
  it('invalidates callbacks on logout, household/area changes, scene exit and unmount, while wallet refreshes stay quiet', () => {
    const { room } = componentHome();
    const { rerender, unmount } = renderHook(({ scene }) => useAudioLifecycle(scene), {
      initialProps: { scene: 'room' },
    });
    let scope = captureAudioScope();
    act(() => useSession.setState({ room: { ...room, coins: 999 } }));
    expect(captureAudioScope()).toBe(scope);
    act(() => useAreas.setState({ activeAreaId: 'other-area' }));
    expect(captureAudioScope()).toBeGreaterThan(scope);
    scope = captureAudioScope();
    act(() => useSession.setState({ room: { ...room, id: 'other-house' } }));
    expect(captureAudioScope()).toBeGreaterThan(scope);
    scope = captureAudioScope();
    act(() => useSession.setState({ profile: null, room: null }));
    expect(captureAudioScope()).toBeGreaterThan(scope);
    scope = captureAudioScope();
    rerender({ scene: 'settings' });
    expect(captureAudioScope()).toBeGreaterThan(scope);
    scope = captureAudioScope();
    unmount();
    expect(captureAudioScope()).toBeGreaterThan(scope);
  });
});
