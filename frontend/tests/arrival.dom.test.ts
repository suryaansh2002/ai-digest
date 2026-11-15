import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  ARRIVAL_DELAY_MS,
  ARRIVAL_MIN_GAP_MS,
  announceArrival,
  resetArrival,
  scheduleArrival,
} from '../src/data/arrival';
import { useAreas } from '../src/data/areas';
import { bus } from '../src/game/bus';
import { useLive } from '../src/data/live';
import { useSession } from '../src/data/session';
import { supabase } from '../src/data/supabase';
import { useOnline } from '../src/lib/online';
import { setTellPartnerWhenHome, useSettings } from '../src/lib/settings';
import { makeProfile } from './fixtures/room';
import { apiError, jsonResponse, mockHttp, type HttpCall } from './support/http';

const me = makeProfile();
const partner = makeProfile({ id: '00000000-0000-4000-8000-000000000003', display_name: 'Ben' });
const here = {
  user_id: partner.id,
  display_name: 'Ben',
  character_key: 'char_01',
  accent_color: '#fff',
};
let calls: HttpCall[];
const arrivals = () => calls.filter((c) => c.url.pathname.endsWith('/v1/presence/arrived'));

beforeEach(() => {
  vi.useFakeTimers();
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: null }, error: null });
  calls = mockHttp(() => jsonResponse({ sent: 1, reason: 'sent' }));
  resetArrival();
  setTellPartnerWhenHome(true);
  useOnline.setState({ online: true });
  useSession.setState({ profile: me, members: [me, partner] });
  useLive.setState({ partner: null });
  useAreas.setState({ activeAreaId: 'area-1' });
  Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true });
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

async function fire(isCurrent = () => true, now?: () => number) {
  scheduleArrival(isCurrent, now);
  await vi.advanceTimersByTimeAsync(ARRIVAL_DELAY_MS + 50);
}

describe('telling my partner I am home', () => {
  it('waits a moment, then asks the server once, naming only the area', async () => {
    scheduleArrival(() => true);
    await vi.advanceTimersByTimeAsync(ARRIVAL_DELAY_MS - 100);
    expect(arrivals()).toHaveLength(0); // presence has not had its moment yet
    await vi.advanceTimersByTimeAsync(200);
    expect(arrivals()).toHaveLength(1);
    expect(arrivals()[0].method).toBe('POST');
    expect(arrivals()[0].body).toEqual({ area_id: 'area-1' });
  });

  it('says nothing if my partner turns up in that moment', async () => {
    scheduleArrival(() => true);
    await vi.advanceTimersByTimeAsync(ARRIVAL_DELAY_MS - 500);
    useLive.setState({ partner: here });
    await vi.advanceTimersByTimeAsync(1000);
    expect(arrivals()).toHaveLength(0);
  });

  it.each([
    ['I have turned it off', () => setTellPartnerWhenHome(false)],
    [
      'the page is hidden',
      () =>
        Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true }),
    ],
    ['I am offline', () => useOnline.setState({ online: false })],
    ['there is no partner in the house yet', () => useSession.setState({ members: [me] })],
    ['my partner is already online', () => useLive.setState({ partner: here })],
  ])('says nothing when %s', async (_why, apply) => {
    apply();
    await fire();
    expect(arrivals()).toHaveLength(0);
  });

  it('says nothing if the connection it was scheduled for has gone', async () => {
    await fire(() => false);
    expect(arrivals()).toHaveLength(0);
  });

  it('can be cancelled before it fires', async () => {
    const cancel = scheduleArrival(() => true);
    cancel();
    await vi.advanceTimersByTimeAsync(ARRIVAL_DELAY_MS * 3);
    expect(arrivals()).toHaveLength(0);
  });

  it('tries at most once every ten minutes from one tab, however often I reconnect', async () => {
    let clock = 1_000_000;
    await fire(
      () => true,
      () => clock,
    );
    await fire(
      () => true,
      () => clock,
    );
    clock += ARRIVAL_MIN_GAP_MS - 1;
    await fire(
      () => true,
      () => clock,
    );
    expect(arrivals()).toHaveLength(1);
    clock += 2;
    await fire(
      () => true,
      () => clock,
    );
    expect(arrivals()).toHaveLength(2); // the server's hour is what really limits it
  });

  it('sends no area when there is none, and never throws when the server fails', async () => {
    useAreas.setState({ activeAreaId: null });
    calls = mockHttp(() => apiError('boom', 502));
    await expect(announceArrival(null)).resolves.toBeUndefined();
    expect(arrivals()[0].body).toEqual({});
    vi.mocked(fetch).mockRejectedValue(new TypeError('offline'));
    await expect(announceArrival('area-1')).resolves.toBeUndefined();
  });
});

describe('the setting', () => {
  it('is on by default and remembered', () => {
    localStorage.clear();
    expect(useSettings.getState().tellPartnerWhenHome).toBe(true);
    setTellPartnerWhenHome(false);
    expect(JSON.parse(localStorage.getItem('pocket-home.settings')!).tellPartnerWhenHome).toBe(
      false,
    );
    setTellPartnerWhenHome(true);
  });
});

describe('a pet greets me when my partner is already home (#112)', () => {
  const welcomes = () => {
    const seen: unknown[] = [];
    const off = bus.on('welcome', () => seen.push(true));
    return { seen, off };
  };

  it('asks the room for a greeting, once, and sends no notification', async () => {
    const { seen, off } = welcomes();
    useLive.setState({ partner: here });
    await fire();
    expect(seen).toHaveLength(1);
    expect(arrivals()).toHaveLength(0);
    off();
  });

  it('does not greet again for a reconnect inside ten minutes, but does for a later real arrival', async () => {
    const { seen, off } = welcomes();
    useLive.setState({ partner: here });
    let t = 1_000_000;
    await fire(
      () => true,
      () => t,
    );
    t += ARRIVAL_MIN_GAP_MS - 1;
    await fire(
      () => true,
      () => t,
    );
    expect(seen).toHaveLength(1);
    t += 2;
    await fire(
      () => true,
      () => t,
    );
    expect(seen).toHaveLength(2);
    off();
  });

  it.each([
    [
      'the page is hidden',
      () =>
        Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true }),
    ],
    ['I am offline', () => useOnline.setState({ online: false })],
    ['I have no partner yet', () => useSession.setState({ members: [me] })],
  ])('stays quiet when %s', async (_name, setUp) => {
    const { seen, off } = welcomes();
    useLive.setState({ partner: here });
    setUp();
    await fire();
    expect(seen).toHaveLength(0);
    off();
  });

  it('does not depend on the notification switch: turning that off only stops the push', async () => {
    const { seen, off } = welcomes();
    setTellPartnerWhenHome(false);
    useLive.setState({ partner: here });
    await fire();
    expect(seen).toHaveLength(1);
    off();
  });

  it('says nothing if I left or the connection was replaced before it fires', async () => {
    const { seen, off } = welcomes();
    useLive.setState({ partner: here });
    await fire(() => false);
    expect(seen).toHaveLength(0);
    off();
  });
});
