import { describe, expect, it } from 'vitest';
import { makeProfile, makeRoom } from './fixtures/room';
import { seedAreas } from './fixtures/areas';

describe('offline snapshot', () => {
  it('round-trips the room state through the stores', async () => {
    const { buildSnapshot, hydrate } = await import('../src/data/offline');
    const { useSession } = await import('../src/data/session');
    const { useItems } = await import('../src/data/items');
    const { usePets } = await import('../src/data/pets');
    const { useQuests } = await import('../src/data/quests');
    const profile = makeProfile();
    const room = makeRoom({
      coins: 42,
      streak_count: 2,
      best_streak: 2,
      last_streak_date: '2026-10-28',
    });
    useSession.setState({
      status: 'ready',
      profile,
      room,
      members: [profile],
      fromSnapshot: false,
    });
    useItems.setState({
      items: [
        {
          id: 'i1',
          room_id: room.id,
          item_key: 'stool',
          is_placed: true,
          tile_x: 1,
          tile_y: 4,
          flipped: false,
          area_id: '00000000-0000-4000-8000-000000000010',
        },
      ],
      loaded: true,
    });
    usePets.setState({ pets: [], eggs: [], loaded: true });
    seedAreas();
    useQuests.setState({ posts: [], reactions: [], loaded: true });
    const snap = buildSnapshot()!;
    expect(snap.room.coins).toBe(42);
    // wipe, then restore
    useSession.setState({ status: 'signedOut', profile: null, room: null, members: [] });
    useItems.setState({ items: [], loaded: false });
    hydrate(JSON.parse(JSON.stringify(snap)));
    expect(useSession.getState()).toMatchObject({ status: 'ready', fromSnapshot: true });
    expect(useSession.getState().room?.coins).toBe(42);
    expect(useItems.getState().items).toHaveLength(1);
  });
  it('builds nothing when signed out', async () => {
    const { buildSnapshot } = await import('../src/data/offline');
    const { useSession } = await import('../src/data/session');
    useSession.setState({ status: 'signedOut', profile: null, room: null });
    expect(buildSnapshot()).toBeNull();
  });
});
