import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  startFurnitureSession,
  requestFurniturePose,
  confirmFurniturePose,
  releaseFurniturePose,
  useFurniturePoses,
} from '../src/data/furniturePoses';
import { useItems } from '../src/data/items';
import { useLive } from '../src/data/live';
import { useAreas } from '../src/data/areas';
import { useSession } from '../src/data/session';
import { furnitureGeometry } from '../src/game/furnitureSpots';
import { componentHome } from './support/components';
import { makeItem } from './fixtures/data';
import { livingId } from './fixtures/areas';

let stops: (() => void)[] = [];
beforeEach(() => {
  componentHome();
  vi.useFakeTimers();
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible');
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true);
  useSession.setState({ fromSnapshot: false });
  useLive.setState({ connection: 'connected' });
});
afterEach(() => {
  stops.forEach((stop) => stop());
  stops = [];
  expect(vi.getTimerCount()).toBe(0);
});
function connect() {
  const { profile, room } = useSession.getState();
  const item = makeItem({ item_key: 'sofa_basic', area_id: livingId, tile_x: 3, tile_y: 3 });
  useItems.setState({ loaded: true, items: [item] });
  const track = vi.fn();
  const session = startFurnitureSession({
    user: profile!.id,
    house: room!.id,
    current: () => true,
    send: vi.fn(),
    track,
  });
  stops.push(session.stop);
  session.connected();
  const meta = {
    user_id: profile!.id,
    display_name: 'Ada',
    character_key: 'char_01',
    accent_color: '#E8527A',
    area_id: livingId,
    view_epoch: useAreas.getState().viewEpoch,
    ...session.presence(),
  };
  session.sync({ [profile!.id]: [meta] });
  const geometry = furnitureGeometry(item)!;
  const target = {
    item: item.id,
    spot: 'A',
    area: livingId,
    epoch: useAreas.getState().viewEpoch,
    placement: geometry.fingerprint,
  };
  return { session, target, item, meta, track };
}
describe('furniture session lifecycle', () => {
  it('does not spend Presence updates on repeated sit/stand transitions', () => {
    const { target, track } = connect();
    track.mockClear();
    for (let n = 0; n < 20; n++) {
      requestFurniturePose(target);
      confirmFurniturePose();
      releaseFurniturePose();
    }
    expect(track).not.toHaveBeenCalled();
    expect(useFurniturePoses.getState().claims).toHaveLength(0);
  });
  it('keeps a confirmed pose and stable Presence through an in-place room metadata refresh', () => {
    const { target, track } = connect();
    requestFurniturePose(target);
    confirmFurniturePose();
    track.mockClear();
    useAreas.setState({ status: 'loading', complete: false });
    expect(useFurniturePoses.getState().local?.phase).toBe('posed');
    useAreas.setState({ status: 'ready', complete: true });
    expect(useFurniturePoses.getState().local?.phase).toBe('posed');
    expect(track).not.toHaveBeenCalled();
  });
  it('publishes only a settled ephemeral pose and releases on a room visit change', () => {
    const { session, target, track } = connect();
    expect(useFurniturePoses.getState().ready).toBe(true);
    requestFurniturePose(target);
    expect(session.presence().furniture_claim).toBeNull();
    confirmFurniturePose();
    expect(session.presence().furniture_claim?.phase).toBe('posed');
    expect(track).toHaveBeenCalled();
    useAreas.setState({ viewEpoch: 'new-visit' });
    expect(useFurniturePoses.getState().local).toBeNull();
    expect(session.presence().furniture_claim).toBeNull();
  });
  it.each(['offline', 'hidden', 'snapshot', 'item-changed', 'connection-lost'])(
    'clears the pose when %s and never restores it automatically',
    (change) => {
      const { target, item } = connect();
      requestFurniturePose(target);
      confirmFurniturePose();
      expect(useFurniturePoses.getState().local?.phase).toBe('posed');
      if (change === 'offline') {
        vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
        window.dispatchEvent(new Event('offline'));
      } else if (change === 'hidden') {
        vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
        document.dispatchEvent(new Event('visibilitychange'));
      } else if (change === 'snapshot') useSession.setState({ fromSnapshot: true });
      else if (change === 'item-changed')
        useItems.setState({ items: [{ ...item, flipped: !item.flipped }] });
      else useLive.setState({ connection: 'reconnecting' });
      expect(useFurniturePoses.getState().local).toBeNull();
      expect(useFurniturePoses.getState().claims).toHaveLength(0);
      vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true);
      vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible');
      useSession.setState({ fromSnapshot: false });
      useLive.setState({ connection: 'connected' });
      window.dispatchEvent(new Event('online'));
      expect(useFurniturePoses.getState().local).toBeNull();
    },
  );
  it('disables duplicate writers and legacy clients and ignores former-connection releases', () => {
    const { session, target, meta } = connect();
    session.sync({ [meta.user_id]: [meta, { ...meta, furniture_connection: 'duplicate' }] });
    expect(useFurniturePoses.getState().reason).toMatch(/duplicate tabs/);
    expect(requestFurniturePose(target)).toBe(false);
    session.sync({ [meta.user_id]: [meta] });
    const seq = requestFurniturePose(target);
    releaseFurniturePose(target, seq as number, 'former-connection');
    expect(useFurniturePoses.getState().local).not.toBeNull();
    const partner = useSession.getState().members.find((m) => m.id !== meta.user_id)!;
    session.sync({
      [meta.user_id]: [meta],
      [partner.id]: [
        {
          user_id: partner.id,
          display_name: partner.display_name,
          character_key: partner.character_key,
          accent_color: partner.accent_color,
        },
      ],
    });
    expect(useFurniturePoses.getState().ready).toBe(false);
    expect(useFurniturePoses.getState().reason).toMatch(/refresh/);
    session.stop();
    expect(useFurniturePoses.getState().connection).toBeNull();
  });
});
