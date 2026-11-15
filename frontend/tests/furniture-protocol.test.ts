import { describe, it, expect } from 'vitest';
import {
  FurnitureCoordinator,
  seatMessage,
  type SeatMessage,
  type SeatMember,
  type SeatTarget,
} from '../src/game/furnitureProtocol';

const member = (connection: string, user: string): SeatMember => ({
  connection,
  user,
  version: 1,
  active: true,
  area: 'living',
  epoch: 'visit',
});
const target = (spot = 'A'): SeatTarget => ({
  item: 'sofa',
  spot,
  area: 'living',
  epoch: 'visit',
  placement: 'version-1',
});
function house() {
  let time = 100;
  let valid = true;
  const queue: { sender: string; message: SeatMessage }[] = [];
  const nodes = new Map<string, FurnitureCoordinator>();
  const make = (id: string, user: string) => {
    const node = new FurnitureCoordinator(id, user, {
      now: () => time,
      send: (message) => queue.push({ sender: id, message }),
      valid: (c) => valid && c.placement === 'version-1',
      changed: () => {},
    });
    nodes.set(id, node);
    node.setConnected(true);
    return node;
  };
  const a = make('a', 'alice'),
    b = make('b', 'bob');
  const members = [member('a', 'alice'), member('b', 'bob')];
  const pump = () => {
    let count = 0;
    while (queue.length) {
      if (++count > 100) throw new Error('Unbounded protocol loop');
      const { sender, message } = queue.shift()!;
      for (const [id, node] of nodes) if (id !== sender) node.receive(message);
    }
  };
  a.setMembers(members);
  b.setMembers(members);
  pump();
  return {
    a,
    b,
    members,
    make,
    pump,
    queue,
    advance: (ms: number) => {
      time += ms;
      for (const node of nodes.values()) node.tick();
      pump();
    },
    invalidate: () => {
      valid = false;
    },
  };
}
describe('temporary furniture coordination', () => {
  it('does not let a retained old scene cancel a newer attempt at the same spot', () => {
    const h = house();
    const old = h.a.request(target());
    const next = h.a.request(target());
    h.pump();
    expect(typeof old).toBe('number');
    expect(typeof next).toBe('number');
    h.a.cancel(target(), old as number);
    h.pump();
    expect(h.a.snapshot().local?.seq).toBe(next);
    h.a.cancel({ ...target(), placement: 'old-placement' }, next as number);
    expect(h.a.snapshot().local?.seq).toBe(next);
    h.a.cancel(target(), next as number);
    h.pump();
    expect(h.a.snapshot().local).toBeNull();
    expect(h.b.snapshot().claims).toHaveLength(0);
  });
  it('grants exactly one owner for simultaneous requests for one spot', () => {
    const h = house();
    h.b.request(target());
    h.a.request(target());
    h.pump();
    expect(h.a.snapshot().claims).toHaveLength(1);
    expect(h.a.snapshot().claims[0].user).toBe('alice');
    expect(h.b.snapshot().local).toBeNull();
    expect(h.b.snapshot().error).toMatch(/taken/);
  });
  it('keeps two different spots independent and confirms only after arrival', () => {
    const h = house();
    h.a.request(target());
    h.b.request(target('B'));
    h.pump();
    expect(h.a.snapshot().claims).toHaveLength(2);
    expect(h.b.snapshot().local?.phase).toBe('approach');
    h.a.arrive();
    h.b.arrive();
    h.pump();
    expect(h.a.snapshot().claims.every((c) => c.phase === 'posed')).toBe(true);
    h.a.cancel();
    h.pump();
    expect(h.b.snapshot().local?.phase).toBe('posed');
    expect(h.b.snapshot().claims).toHaveLength(1);
  });
  it('never revives a cancelled request when its grant arrives late', () => {
    const h = house();
    h.b.request(target());
    h.b.cancel();
    h.pump();
    expect(h.b.snapshot().local).toBeNull();
    expect(h.a.snapshot().claims).toHaveLength(0);
  });
  it('fences an older cancel from a newer request', () => {
    const h = house();
    h.b.request(target());
    h.pump();
    h.b.cancel();
    h.b.request(target('B'));
    h.queue.reverse();
    h.pump();
    expect(h.b.snapshot().local?.spot).toBe('B');
  });
  it('retains settled poses when presence metadata refreshes', () => {
    const h = house();
    h.b.request(target());
    h.pump();
    h.b.arrive();
    h.pump();
    h.a.setMembers(h.members.map((m) => ({ ...m })));
    h.b.setMembers(h.members.map((m) => ({ ...m })));
    h.pump();
    expect(h.b.snapshot().local?.phase).toBe('posed');
    expect(h.b.snapshot().ready).toBe(true);
  });
  it('keeps the remaining holder seated through leader departure and late join', () => {
    const h = house();
    h.b.request(target());
    h.pump();
    h.b.arrive();
    h.pump();
    h.a.setConnected(false);
    h.b.setMembers([h.members[1]]);
    h.pump();
    h.advance(4001);
    expect(h.b.snapshot().local?.phase).toBe('posed');
    const c = h.make('c', 'alice');
    const members = [h.members[1], member('c', 'alice')];
    h.b.setMembers(members);
    c.setMembers(members);
    h.pump();
    expect(c.snapshot().claims[0].user).toBe('bob');
    expect(h.b.snapshot().local?.phase).toBe('posed');
    c.request(target('B'));
    h.pump();
    expect(c.snapshot().local?.spot).toBe('B');
  });
  it('reconciles a new leader from live confirmed presence before granting another seat', () => {
    const h = house();
    h.b.request(target());
    h.pump();
    h.b.arrive();
    h.pump();
    h.a.setConnected(false);
    const c = h.make('0', 'alice');
    const members = [{ ...h.members[1], claim: h.b.snapshot().local }, member('0', 'alice')];
    c.setMembers(members);
    expect(c.snapshot().ready).toBe(false);
    h.b.setMembers(members);
    h.pump();
    expect(c.snapshot().ready).toBe(true);
    expect(c.snapshot().claims[0].user).toBe('bob');
    expect(h.b.snapshot().local?.phase).toBe('posed');
  });
  it('pauses grants during a partner reload overlap without ejecting the unique settled owner', () => {
    const h = house();
    h.a.request(target());
    h.a.arrive();
    h.pump();
    h.a.setMembers([...h.members, member('c', 'bob')]);
    expect(h.a.snapshot().ready).toBe(false);
    expect(h.a.snapshot().local?.phase).toBe('posed');
    expect(h.a.request(target('B'))).toBe(false);
    h.a.setMembers([h.members[0], member('c', 'bob')]);
    expect(h.a.snapshot().local?.phase).toBe('posed');
    expect(h.a.snapshot().ready).toBe(false); // Wait for the new peer's reconciliation reply.
  });
  it('recovers a just-confirmed pose when the new leader saw an older empty presence checkpoint', () => {
    const h = house();
    h.b.request(target());
    h.pump();
    h.b.arrive();
    h.pump();
    h.a.setConnected(false);
    const c = h.make('0', 'alice');
    const roster = [h.members[1], member('0', 'alice')]; // No claim in presence yet.
    c.setMembers(roster);
    h.b.setMembers(roster);
    h.pump();
    expect(h.b.snapshot().local?.phase).toBe('posed');
    expect(c.snapshot().claims[0]?.user).toBe('bob');
    expect(c.snapshot().ready).toBe(true);
  });
  it('rejects duplicate-account writers and older protocol clients without affecting movement code', () => {
    const h = house();
    h.a.setMembers([member('a', 'alice'), member('b', 'alice')]);
    expect(h.a.snapshot().ready).toBe(false);
    expect(h.a.request(target())).toBe(false);
    h.a.setMembers([h.members[0], { ...h.members[1], version: 0 }]);
    expect(h.a.snapshot().reason).toMatch(/refresh/);
  });
  it('releases poses when their item or visit is no longer valid', () => {
    const h = house();
    h.a.request(target());
    h.a.arrive();
    h.pump();
    h.invalidate();
    h.advance(250);
    expect(h.a.snapshot().claims).toHaveLength(0);
    expect(h.b.snapshot().claims).toHaveLength(0);
  });
  it('times out missing replies and rejects old-term packets', () => {
    const h = house();
    h.b.request(target());
    const delayed = h.queue.splice(0);
    h.advance(2501);
    expect(h.b.snapshot().local).toBeNull();
    expect(h.b.snapshot().error).toMatch(/respond/);
    h.b.receive({
      ...delayed[0].message,
      kind: 'state',
      claims: [],
      revision: 999,
      paused: false,
      term: 'old',
    });
    expect(h.b.snapshot().local).toBeNull();
  });
  it('bounds approach duration even if the client keeps renewing', () => {
    const h = house();
    h.b.request(target());
    h.pump();
    for (let i = 0; i < 16; i++) h.advance(2000);
    expect(h.b.snapshot().local).toBeNull();
    expect(h.a.snapshot().claims).toHaveLength(0);
  });
  it('expires a disconnected holder even when its cancel packet is lost', () => {
    const h = house();
    h.b.request(target());
    h.pump();
    h.b.arrive();
    h.pump();
    h.b.setConnected(false);
    h.queue.length = 0; // Simulate a lost cancel while presence is still stale.
    h.advance(12001);
    expect(h.a.snapshot().claims).toHaveLength(0);
    expect(h.a.request(target())).not.toBe(false);
  });
  it('clears follower poses and stops granting when the leader silently disappears', () => {
    const h = house();
    h.b.request(target());
    h.pump();
    h.b.arrive();
    h.pump();
    h.a.setConnected(false);
    h.queue.length = 0;
    h.advance(12001);
    expect(h.b.snapshot().local).toBeNull();
    expect(h.b.snapshot().ready).toBe(false);
  });
  it('validates wire bounds rather than trusting arbitrary payloads', () => {
    expect(
      seatMessage({
        v: 1,
        kind: 'state',
        term: 't',
        from: 'a',
        revision: 1,
        paused: false,
        claims: [],
      }),
    ).toBe(true);
    expect(
      seatMessage({
        v: 1,
        kind: 'state',
        term: 't',
        from: 'a',
        revision: NaN,
        paused: false,
        claims: [],
      }),
    ).toBe(false);
    expect(
      seatMessage({
        v: 1,
        kind: 'request',
        term: 't',
        from: 'a',
        seq: 1,
        target: { ...target(), placement: 'x'.repeat(1025) },
      }),
    ).toBe(false);
  });
});
