import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { COSY_MS, COSY_RETRY_MS, startTogether, useTogether } from '../src/data/together';
import { useFurniturePoses } from '../src/data/furniturePoses';
import { useItems } from '../src/data/items';
import { useSession } from '../src/data/session';
import { useAreas } from '../src/data/areas';
import { supabase } from '../src/data/supabase';
import { useOnline } from '../src/lib/online';
import { setTellPartnerWhenSleeping } from '../src/lib/settings';
import { furnitureGeometry } from '../src/game/furnitureSpots';
import type { SeatClaim } from '../src/game/furnitureProtocol';
import { componentHome } from './support/components';
import { jsonResponse, mockHttp, type HttpCall } from './support/http';
import { makeItem } from './fixtures/data';
import { livingId } from './fixtures/areas';

const PARTNER = '00000000-0000-4000-8000-000000000003';
let calls: HttpCall[];
let answers: unknown[];
let stop: (() => void) | undefined;
const rewards = () => calls.filter((c) => c.url.pathname.endsWith('/rpc/claim_cosy_time'));
const goodnights = () => calls.filter((c) => c.url.pathname.endsWith('/v1/presence/asleep'));

const sofa = makeItem({
  id: '00000000-0000-4000-8000-0000000000f1',
  item_key: 'sofa_basic',
  area_id: livingId,
  tile_x: 3,
  tile_y: 3,
});
const bed = makeItem({
  id: '00000000-0000-4000-8000-0000000000f2',
  item_key: 'bed_basic',
  area_id: livingId,
  tile_x: 3,
  tile_y: 3,
});
function claimsOn(item: typeof sofa, who: string[]): SeatClaim[] {
  const geometry = furnitureGeometry(item)!;
  return who.map((user, index) => ({
    item: item.id,
    spot: geometry.spots[index].id,
    area: livingId,
    epoch: useAreas.getState().viewEpoch,
    placement: geometry.fingerprint,
    connection: `c-${user}`,
    user,
    seq: 1,
    phase: 'posed',
  }));
}
const setClaims = (claims: SeatClaim[]) => useFurniturePoses.setState({ claims });
function begin() {
  const { profile, room } = useSession.getState();
  stop = startTogether({ user: profile!.id, house: room!.id, current: () => true });
  return profile!.id;
}

beforeEach(() => {
  componentHome();
  vi.useFakeTimers();
  answers = [];
  calls = mockHttp((call) => {
    if (call.url.pathname.endsWith('/rpc/claim_cosy_time'))
      return jsonResponse(answers.shift() ?? { paid: 0, reason: 'too_soon', remaining: 1 });
    return jsonResponse({ sent: 1, reason: 'sent' });
  });
  useItems.setState({ loaded: true, items: [sofa, bed, doubleBed] });
  setClaims([]);
  setTellPartnerWhenSleeping(true);
  useOnline.setState({ online: true });
  useTogether.setState({ resting: null, together: null });
});
afterEach(() => {
  stop?.();
  stop = undefined;
  expect(vi.getTimerCount()).toBe(0);
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const doubleBed = makeItem({
  id: '00000000-0000-4000-8000-0000000000f3',
  item_key: 'bed_double_blue',
  area_id: livingId,
  tile_x: 3,
  tile_y: 3,
});

describe('cosy-time coins', () => {
  it('claims once after the pair have stayed together, and shows the new wallet total', async () => {
    answers.push({ paid: 2, reason: 'paid', coins: 502, remaining: 2, claimed_today: 1 });
    const me = begin();
    setClaims(claimsOn(sofa, [me, PARTNER]));
    expect(useTogether.getState().together?.kind).toBe('sit');
    await vi.advanceTimersByTimeAsync(COSY_MS - 100);
    expect(rewards()).toHaveLength(0); // not yet: they have only just sat down
    await vi.advanceTimersByTimeAsync(200);
    expect(rewards()).toHaveLength(1);
    expect(rewards()[0].body).toEqual({ p_room: useSession.getState().room!.id });
    expect(useSession.getState().room!.coins).toBe(502);
  });

  it('claims again after another stretch together, until the server says the day is used up', async () => {
    answers.push(
      { paid: 2, reason: 'paid', coins: 502, remaining: 1 },
      { paid: 2, reason: 'paid', coins: 504, remaining: 0 },
      { paid: 0, reason: 'daily_cap', remaining: 0 },
    );
    const me = begin();
    setClaims(claimsOn(sofa, [me, PARTNER]));
    await vi.advanceTimersByTimeAsync(COSY_MS * 3 + 100);
    expect(rewards()).toHaveLength(3);
    // Used up for today: staying longer asks for nothing more.
    await vi.advanceTimersByTimeAsync(COSY_MS * 5);
    expect(rewards()).toHaveLength(3);
    expect(useSession.getState().room!.coins).toBe(504);
  });

  it('asks again shortly when the server says it came too soon', async () => {
    answers.push(
      { paid: 0, reason: 'too_soon', remaining: 2 },
      { paid: 2, reason: 'paid', coins: 502, remaining: 1 },
    );
    const me = begin();
    setClaims(claimsOn(sofa, [me, PARTNER]));
    await vi.advanceTimersByTimeAsync(COSY_MS + 100);
    expect(rewards()).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(COSY_RETRY_MS + 100);
    expect(rewards()).toHaveLength(2);
    expect(useSession.getState().room!.coins).toBe(502);
  });

  it('claims nothing if either of them stands up before the time is up, and starts over after', async () => {
    const me = begin();
    setClaims(claimsOn(sofa, [me, PARTNER]));
    await vi.advanceTimersByTimeAsync(COSY_MS - 1000);
    setClaims(claimsOn(sofa, [me]));
    expect(useTogether.getState().together).toBeNull();
    await vi.advanceTimersByTimeAsync(COSY_MS * 2);
    expect(rewards()).toHaveLength(0);
    answers.push({ paid: 2, reason: 'paid', coins: 502, remaining: 2 });
    setClaims(claimsOn(sofa, [me, PARTNER]));
    await vi.advanceTimersByTimeAsync(COSY_MS - 100);
    expect(rewards()).toHaveLength(0); // the earlier stretch does not count
    await vi.advanceTimersByTimeAsync(200);
    expect(rewards()).toHaveLength(1);
  });

  it('claims nothing while on different pieces, and never from a one-person house', async () => {
    const me = begin();
    setClaims([...claimsOn(sofa, [me]), ...claimsOn(bed, [PARTNER])]);
    await vi.advanceTimersByTimeAsync(COSY_MS * 2);
    expect(rewards()).toHaveLength(0);
  });

  it('does not touch the wallet when the answer is missing or the request fails', async () => {
    calls = mockHttp(() => jsonResponse({ message: 'down' }, 500));
    const me = begin();
    const before = useSession.getState().room!.coins;
    setClaims(claimsOn(sofa, [me, PARTNER]));
    await vi.advanceTimersByTimeAsync(COSY_MS + 100);
    expect(rewards()).toHaveLength(1);
    expect(useSession.getState().room!.coins).toBe(before);
    // It tries again after another stretch, not in a tight loop.
    await vi.advanceTimersByTimeAsync(1000);
    expect(rewards()).toHaveLength(1);
  });

  it('stops everything when the connection ends', async () => {
    const me = begin();
    setClaims(claimsOn(sofa, [me, PARTNER]));
    stop?.();
    stop = undefined;
    expect(useTogether.getState().together).toBeNull();
    await vi.advanceTimersByTimeAsync(COSY_MS * 2);
    expect(rewards()).toHaveLength(0);
  });
});

describe('goodnight', () => {
  it('asks the server once when I settle into a bed, naming nothing', async () => {
    const me = begin();
    setClaims(claimsOn(doubleBed, [me]));
    await vi.advanceTimersByTimeAsync(10);
    expect(useTogether.getState().resting?.kind).toBe('sleep');
    expect(goodnights()).toHaveLength(1);
    expect(goodnights()[0].method).toBe('POST');
    expect(goodnights()[0].body).toBeUndefined();
    // Staying in bed, or my partner joining, does not send another.
    setClaims(claimsOn(doubleBed, [me, PARTNER]));
    await vi.advanceTimersByTimeAsync(10);
    expect(goodnights()).toHaveLength(1);
  });

  it('says nothing for a sofa, or when I turned it off, or when offline, or with nobody to tell', async () => {
    const me = begin();
    setClaims(claimsOn(sofa, [me]));
    await vi.advanceTimersByTimeAsync(10);
    setClaims([]);
    setTellPartnerWhenSleeping(false);
    setClaims(claimsOn(bed, [me]));
    await vi.advanceTimersByTimeAsync(10);
    setClaims([]);
    setTellPartnerWhenSleeping(true);
    useOnline.setState({ online: false });
    setClaims(claimsOn(bed, [me]));
    await vi.advanceTimersByTimeAsync(10);
    setClaims([]);
    useOnline.setState({ online: true });
    useSession.setState({ members: [useSession.getState().profile!] });
    setClaims(claimsOn(bed, [me]));
    await vi.advanceTimersByTimeAsync(10);
    expect(goodnights()).toHaveLength(0);
  });

  it('is not sent for a bed I am only walking towards', async () => {
    const me = begin();
    setClaims(claimsOn(bed, [me]).map((c) => ({ ...c, phase: 'approach' as const })));
    await vi.advanceTimersByTimeAsync(10);
    expect(goodnights()).toHaveLength(0);
  });

  it('is sent again when I get back into bed later (the server keeps the cooldown)', async () => {
    const me = begin();
    setClaims(claimsOn(bed, [me]));
    await vi.advanceTimersByTimeAsync(10);
    setClaims([]);
    setClaims(claimsOn(bed, [me]));
    await vi.advanceTimersByTimeAsync(10);
    expect(goodnights()).toHaveLength(2);
  });
});

beforeEach(() => {
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: null }, error: null });
});
