import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  useFurniturePoses,
  requestFurniturePose,
  releaseFurniturePose,
  confirmFurniturePose,
} from '../src/data/furniturePoses';
import { FurnitureInteractionController } from '../src/game/furnitureController';
import type { Avatar } from '../src/game/entities/Avatar';
import { buildWalkGrid, tileCentre, type Tile } from '../src/game/grid';
import { useFurnitureUi } from '../src/features/room/furnitureUi';
import { makeItem } from './fixtures/data';
import type { SeatClaim, SeatTarget } from '../src/game/furnitureProtocol';

vi.mock('../src/data/furniturePoses', async (original) => ({
  ...(await original<typeof import('../src/data/furniturePoses')>()),
  requestFurniturePose: vi.fn(),
  releaseFurniturePose: vi.fn(),
  confirmFurniturePose: vi.fn(),
}));
beforeEach(() => {
  useFurniturePoses.setState({ ready: true, connection: 'connection', claims: [], local: null });
  vi.mocked(requestFurniturePose).mockReturnValue(1);
});
function fixture() {
  const item = makeItem({ item_key: 'sofa_basic', tile_x: 3, tile_y: 3 });
  const grid = buildWalkGrid();
  let items = [item],
    epoch = 'visit',
    path: Tile[] = [];
  const pose = vi.fn();
  const mine = {
    ...tileCentre({ x: 6, y: 7 }),
    canUseFurniture: () => true,
    setFurniturePose: pose,
  };
  const message = vi.fn();
  const controller = new FurnitureInteractionController({
    mine: mine as unknown as Avatar,
    partner: () => null,
    items: () => items,
    grid: () => grid,
    epoch: () => epoch,
    area: () => item.area_id,
    walk: (next) => {
      path = next;
    },
    pathEmpty: () => !path.length,
    stopWalk: () => {
      path = [];
    },
    safeFloor: vi.fn(),
    message,
  });
  const grant = (seq = 1) => {
    const target = vi.mocked(requestFurniturePose).mock.calls.at(-1)![0];
    const claim: SeatClaim = {
      ...target,
      seq,
      user: 'me',
      connection: 'connection',
      phase: 'approach',
    };
    useFurniturePoses.setState({ local: claim, claims: [claim], waiting: false });
    return claim;
  };
  return {
    controller,
    item,
    grid,
    mine,
    pose,
    message,
    grant,
    arrive: () => {
      Object.assign(mine, tileCentre(path.at(-1)!));
      path = [];
      controller.update();
    },
    items: (next: typeof items) => {
      items = next;
    },
    visit: () => {
      epoch = 'next-visit';
    },
  };
}
describe('cancellable furniture approach', () => {
  it('waits for a grant, walks once, and shows a pose only after confirmed arrival', () => {
    const f = fixture();
    f.controller.request(f.item.id);
    expect(useFurnitureUi.getState().activity?.status).toBe('waiting');
    const claim = f.grant();
    expect(useFurnitureUi.getState().activity?.status).toBe('approaching');
    expect(f.pose).not.toHaveBeenCalledWith(expect.objectContaining({ item: f.item.id }));
    f.arrive();
    expect(confirmFurniturePose).toHaveBeenCalledTimes(1);
    useFurniturePoses.setState({ local: { ...claim, phase: 'posed' } });
    expect(f.pose).toHaveBeenCalledWith(
      expect.objectContaining({ item: f.item.id, spot: claim.spot }),
    );
    expect(useFurnitureUi.getState().activity?.status).toBe('posed');
    f.controller.dispose();
  });
  it('still walks to the approach tile centre when the avatar already stands inside that tile off-centre', () => {
    const f = fixture();
    f.controller.request(f.item.id);
    f.grant();
    f.arrive();
    f.controller.cancel(true);
    f.message.mockClear();
    vi.mocked(confirmFurniturePose).mockClear();
    // Standing up leaves the avatar inside the approach tile, not on its centre.
    f.mine.x += 7;
    f.controller.request(f.item.id);
    f.grant();
    f.controller.update();
    expect(f.message).not.toHaveBeenCalled();
    expect(useFurnitureUi.getState().activity?.status).toBe('approaching');
    f.arrive();
    expect(confirmFurniturePose).toHaveBeenCalledTimes(1);
    f.controller.dispose();
  });
  it('a cancelled late grant never starts walking or revives an animation', () => {
    const f = fixture();
    f.controller.request(f.item.id);
    f.controller.cancel(true);
    f.pose.mockClear();
    f.grant();
    f.controller.update();
    expect(f.pose).not.toHaveBeenCalled();
    expect(useFurnitureUi.getState().activity).toBeNull();
    expect(releaseFurniturePose).toHaveBeenCalledWith(expect.any(Object), 1, 'connection');
    f.controller.dispose();
  });
  it.each(['visit', 'placement', 'removed'] as const)(
    'cancels an unfinished approach after %s changes',
    (kind) => {
      const f = fixture();
      f.controller.request(f.item.id);
      f.grant();
      if (kind === 'visit') f.visit();
      else f.items(kind === 'removed' ? [] : [{ ...f.item, flipped: true }]);
      f.controller.update();
      expect(useFurnitureUi.getState().activity).toBeNull();
      expect(releaseFurniturePose).toHaveBeenCalled();
      f.controller.dispose();
    },
  );
  it('does not request a reservation if every approach is blocked', () => {
    const f = fixture();
    f.grid.forEach((row) => row.fill(1));
    f.controller.request(f.item.id);
    expect(requestFurniturePose).not.toHaveBeenCalled();
    expect(f.message).toHaveBeenCalledWith("Can't reach this spot.");
    f.controller.dispose();
  });
  it('disposing an older controller preserves a newer scene activity', () => {
    const f = fixture();
    f.controller.request(f.item.id);
    const next = { ...useFurnitureUi.getState().activity!, key: 'next-controller' };
    useFurnitureUi.setState({ activity: next });
    f.controller.dispose();
    expect(useFurnitureUi.getState().activity).toEqual(next);
    const target = vi.mocked(requestFurniturePose).mock.calls[0][0] as SeatTarget;
    expect(releaseFurniturePose).toHaveBeenCalledWith(target, 1, 'connection');
  });
});
