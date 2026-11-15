import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';
import { RoomNavigator } from '../src/features/room/RoomNavigator';
import { roomCards } from '../src/features/room/roomCards';
import { useAreas } from '../src/data/areas';
import { componentHome } from './support/components';
import { seedModernStyles } from './fixtures/styles';
import { makeItem } from './fixtures/data';

beforeEach(() => {
  componentHome();
  seedModernStyles();
});

it('counts placed owned furnishings, excludes unknown/inventory/foreign items and bounds icons', () => {
  const { room, areas } = seedModernStyles();
  const items = [
    makeItem({ item_key: 'sofa_basic' }),
    makeItem({ id: 'second' }),
    makeItem({ id: 'third', item_key: 'bed_basic' }),
    makeItem({ id: 'fourth', item_key: 'plant_basic' }),
    makeItem({ id: 'stored', is_placed: false }),
    makeItem({ id: 'foreign', room_id: 'other-house' }),
    makeItem({ id: 'unknown', item_key: 'constructor' }),
  ];
  const summary = roomCards(room, areas, useAreas.getState().templates, items)[0];
  expect(summary.itemCount).toBe(4);
  expect(summary.furniture).toHaveLength(3);
  expect(summary.furniture).not.toContain('constructor');
  expect(summary.area.id).toBe(areas[0].id);
});

it('uses saved area styles and template ordinals independently of custom room names', () => {
  const { room, areas } = seedModernStyles();
  const extra = {
    ...areas[2],
    id: 'extra-bedroom',
    name: 'Library',
    starter_slot: null,
    wall_key: 'wall_wood',
    floor_key: 'floor_brick',
    theme_revision: 4,
  };
  const result = roomCards(room, [...areas, extra], useAreas.getState().templates, []);
  expect(result.at(-1)).toMatchObject({
    area: { name: 'Library' },
    description: 'Bedroom 2',
    style: { wall_key: 'wall_wood', floor_key: 'floor_brick' },
  });
  expect(result[0].style.wall_key).toBe('wall_default');
});

it('uses one observer for a large list and disposes offscreen artwork and the observer', async () => {
  let callback!: IntersectionObserverCallback;
  const observe = vi.fn(),
    disconnect = vi.fn();
  class Observer {
    constructor(cb: IntersectionObserverCallback) {
      callback = cb;
    }
    observe = observe;
    disconnect = disconnect;
  }
  vi.stubGlobal('IntersectionObserver', Observer);
  const state = useAreas.getState();
  useAreas.setState({
    areas: Array.from({ length: 40 }, (_, i) => ({
      ...state.areas[0],
      id: `room-${i}`,
      name: `Room ${i}`,
    })),
    activeAreaId: 'room-0',
    livingAreaId: 'room-0',
  });
  const user = userEvent.setup(),
    view = render(<RoomNavigator />);
  await user.click(screen.getByRole('button', { name: 'Rooms' }));
  expect(observe).toHaveBeenCalledTimes(40);
  const cards = [...view.container.querySelectorAll('[data-room-card]')];
  expect(view.container.querySelectorAll('[style*="background-image"]')).toHaveLength(0);
  act(() =>
    callback(
      [
        { target: cards[0], isIntersecting: true },
        { target: cards[1], isIntersecting: true },
      ] as IntersectionObserverEntry[],
      {} as IntersectionObserver,
    ),
  );
  expect(cards[0].querySelectorAll('[style*="background-image"]').length).toBeGreaterThan(0);
  expect(cards[2].querySelectorAll('[style*="background-image"]')).toHaveLength(0);
  act(() =>
    callback(
      [{ target: cards[0], isIntersecting: false }] as IntersectionObserverEntry[],
      {} as IntersectionObserver,
    ),
  );
  expect(cards[0].querySelectorAll('[style*="background-image"]')).toHaveLength(0);
  view.unmount();
  expect(disconnect).toHaveBeenCalledOnce();
});
