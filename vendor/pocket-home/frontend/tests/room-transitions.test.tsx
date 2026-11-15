import { useRef } from 'react';
import { act, render } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { useRoomTransition } from '../src/features/room/useRoomTransition';
import { selectArea, useAreas } from '../src/data/areas';
import { useSettings } from '../src/lib/settings';
import { useEdit } from '../src/features/decorate/editStore';
import { componentHome } from './support/components';
import { seedModernStyles } from './fixtures/styles';

let fixture: ReturnType<typeof seedModernStyles>;
const animations: Array<{
  cancel: ReturnType<typeof vi.fn>;
  onfinish: (() => void) | null;
  oncancel: (() => void) | null;
}> = [];
const animate = vi.fn();
const originalAnimate = Object.getOwnPropertyDescriptor(Element.prototype, 'animate');
beforeEach(() => {
  componentHome();
  fixture = seedModernStyles();
  useSettings.setState({ motion: 'full' });
  animations.length = 0;
  animate.mockReset().mockImplementation(() => {
    expect(useEdit.getState().editing).toBe(false);
    const animation = { cancel: vi.fn(), onfinish: null, oncancel: null };
    animations.push(animation);
    return animation;
  });
  Object.defineProperty(Element.prototype, 'animate', { configurable: true, value: animate });
});
afterEach(() => {
  if (originalAnimate) Object.defineProperty(Element.prototype, 'animate', originalAnimate);
  else Reflect.deleteProperty(Element.prototype, 'animate');
});

function Harness({ active = true }: { active?: boolean }) {
  const host = useRef<HTMLDivElement>(null);
  useRoomTransition(host, active, true);
  return <div ref={host} />;
}

it('selects and clears Edit before starting a short fade that never makes the canvas invisible', () => {
  render(<Harness />);
  useEdit.setState({ editing: true });
  act(() => {
    expect(selectArea(fixture.areas[1].id)).toBe(true);
  });
  expect(useAreas.getState().activeAreaId).toBe(fixture.areas[1].id);
  expect(animate).toHaveBeenCalledOnce();
  const [frames, options] = animate.mock.calls[0];
  expect(frames[0].opacity).toBeGreaterThan(0);
  expect(frames.at(-1).opacity).toBe(1);
  expect(options.duration).toBeLessThanOrEqual(200);
  expect(options.fill).toBeUndefined();
});

it('bounds rapid switches to one fade and ignores an older completion', () => {
  const view = render(<Harness />);
  act(() => selectArea(fixture.areas[1].id));
  const oldFinish = animations[0].onfinish!;
  act(() => selectArea(fixture.areas[2].id));
  expect(animations[0].cancel).toHaveBeenCalledOnce();
  oldFinish();
  view.unmount();
  expect(animations[1].cancel).toHaveBeenCalledOnce();
  expect(useAreas.getState().activeAreaId).toBe(fixture.areas[2].id);
});

it('keeps same-room selection and remote style metadata quiet', () => {
  render(<Harness />);
  act(() => {
    selectArea(fixture.areas[0].id);
    useAreas.setState({ areas: fixture.areas.map((area) => ({ ...area, wall_key: 'wall_wood' })) });
  });
  expect(animate).not.toHaveBeenCalled();
});

it.each(['hidden', 'settings', 'scope', 'visit', 'inactive'])(
  'cancels active work on %s cleanup',
  (reason) => {
    const view = render(<Harness />);
    act(() => selectArea(fixture.areas[1].id));
    if (reason === 'hidden') {
      vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
      act(() => document.dispatchEvent(new Event('visibilitychange')));
    }
    if (reason === 'settings') act(() => useSettings.setState({ motion: 'reduce' }));
    if (reason === 'scope') act(() => useAreas.setState({ scopeId: 'new-session' }));
    if (reason === 'visit') act(() => useAreas.setState({ viewEpoch: 'new-visit' }));
    if (reason === 'inactive') view.rerender(<Harness active={false} />);
    expect(animations[0].cancel).toHaveBeenCalledOnce();
  },
);

it('switches immediately without animation for reduced motion', () => {
  useSettings.setState({ motion: 'reduce' });
  render(<Harness />);
  act(() => selectArea(fixture.areas[1].id));
  expect(useAreas.getState().activeAreaId).toBe(fixture.areas[1].id);
  expect(animate).not.toHaveBeenCalled();
});

it('follows a changed system motion preference and removes its listener on disposal', () => {
  const media = Object.assign(new EventTarget(), { matches: false });
  const remove = vi.spyOn(media, 'removeEventListener');
  vi.stubGlobal('matchMedia', () => media);
  useSettings.setState({ motion: 'system' });
  const view = render(<Harness />);
  act(() => selectArea(fixture.areas[1].id));
  media.matches = true;
  act(() => media.dispatchEvent(new Event('change')));
  expect(animations[0].cancel).toHaveBeenCalledOnce();
  act(() => selectArea(fixture.areas[2].id));
  expect(animate).toHaveBeenCalledOnce();
  view.unmount();
  expect(remove).toHaveBeenCalledWith('change', expect.any(Function));
});
