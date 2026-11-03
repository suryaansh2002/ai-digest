import { beforeEach, describe, expect, it, vi } from 'vitest';
import { loadAreas, useAreas } from '../src/data/areas';
import {
  fetchAreaQuote,
  purchaseArea,
  reconcileAreaPurchase,
  retryAreaPurchase,
  validAreaName,
} from '../src/data/areaPurchases';
import { persistPendingPurchase, readPendingPurchase } from '../src/data/pendingAreaPurchase';
import { useSession } from '../src/data/session';
import { useOnline } from '../src/lib/online';
import { supabase } from '../src/data/supabase';
import type { AreaQuote, AreaReceipt } from '../src/data/types';
import { areaFixture, areaResponse, makeArea, seedAreas } from './fixtures/areas';
import { makeProfile, makeRoom } from './fixtures/room';
import { apiError, deferred, jsonResponse, mockHttp } from './support/http';
import { memoryStorage } from './support/storage';

const quote = (overrides: Partial<AreaQuote> = {}): AreaQuote => ({
  room_id: makeRoom().id,
  template_key: 'bedroom',
  house_type_key: 'starter_cottage',
  house_type_version: 1,
  total_owned: 4,
  template_owned: 1,
  max_total_rooms: 6,
  max_template_rooms: 3,
  coins: 1000,
  pricing_version: 1,
  price: 200,
  purchase_ordinal: 1,
  affordable: true,
  status: 'available',
  ...overrides,
});
const purchased = makeArea({
  id: '00000000-0000-4000-8000-000000000020',
  template_key: 'bedroom',
  name: 'Guest room',
  starter_slot: null,
});
function receipt(requestId: string): AreaReceipt {
  return {
    id: 'receipt-1',
    room_id: makeRoom().id,
    area_id: purchased.id,
    actor_id: makeProfile().id,
    request_id: requestId,
    template_key: 'bedroom',
    requested_name: 'Guest room',
    coins_paid: 200,
  };
}
beforeEach(() => {
  vi.stubGlobal('localStorage', memoryStorage());
  useOnline.setState({ online: true });
  useSession.setState({
    status: 'ready',
    profile: makeProfile(),
    room: makeRoom({ coins: 1000 }),
    fromSnapshot: false,
  });
  seedAreas();
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: null }, error: null });
});

describe('durable purchase intent', () => {
  it('persists before dispatch, confirms the quoted price and opens the purchased room', async () => {
    const calls = mockHttp(({ url, body }) => {
      if (url.pathname.endsWith('/rpc/buy_area')) {
        expect(readPendingPurchase(makeProfile().id, makeRoom().id)?.body).toEqual(body);
        return jsonResponse(receipt((body as { p_request_id: string }).p_request_id));
      }
      if (url.pathname.endsWith('/areas')) return jsonResponse([...areaFixture().areas, purchased]);
      if (url.pathname.endsWith('/rooms')) return jsonResponse(makeRoom({ coins: 800 }));
      return areaResponse(url)!;
    });
    expect(await purchaseArea(quote(), 'Guest room')).toBeNull();
    expect(calls.find((c) => c.url.pathname.endsWith('/rpc/buy_area'))?.body).toMatchObject({
      p_expected_price: 200,
      p_expected_ordinal: 1,
      p_template: 'bedroom',
    });
    expect(useAreas.getState().activeAreaId).toBe(purchased.id);
    expect(useAreas.getState().pending).toBeNull();
    expect(readPendingPurchase(makeProfile().id, makeRoom().id)).toBeNull();
  });
  it('does not spend when storage cannot retain the request', async () => {
    vi.spyOn(localStorage, 'setItem').mockImplementation(() => {
      throw new Error('storage blocked');
    });
    mockHttp(() => jsonResponse(null));
    expect(await purchaseArea(quote(), 'Guest room')).toContain('storage is unavailable');
    expect(fetch).not.toHaveBeenCalled();
  });
  it('retains unknown results across reload and retries the identical request', async () => {
    let first = true,
      saved = '';
    const calls = mockHttp(({ url, body }) => {
      if (url.pathname.endsWith('/rpc/buy_area')) {
        saved = (body as { p_request_id: string }).p_request_id;
        if (first) {
          first = false;
          return jsonResponse({ message: 'upstream lost', code: 'UPSTREAM' }, 503);
        }
        return jsonResponse(receipt(saved));
      }
      if (url.pathname.endsWith('/areas')) return jsonResponse([...areaFixture().areas, purchased]);
      if (url.pathname.endsWith('/rooms')) return jsonResponse(makeRoom({ coins: 800 }));
      return areaResponse(url)!;
    });
    expect(await purchaseArea(quote(), 'Guest room')).toContain('Check the result');
    expect(useAreas.getState().pending?.body.p_request_id).toBe(saved);
    expect(await purchaseArea(quote(), 'Another room')).toContain('previous purchase');
    useAreas.setState({ pending: null });
    await loadAreas(makeRoom(), makeProfile().id);
    expect(useAreas.getState().pending?.body.p_request_id).toBe(saved);
    expect(await retryAreaPurchase()).toBeNull();
    const posts = calls.filter((c) => c.url.pathname.endsWith('/rpc/buy_area'));
    expect(posts).toHaveLength(2);
    expect(posts[0].body).toEqual(posts[1].body);
  });
  it('does not clear an uncertain purchase merely because its receipt is not visible yet', async () => {
    mockHttp(({ url }) =>
      url.pathname.endsWith('/area_purchases')
        ? jsonResponse(null)
        : jsonResponse({ message: 'lost', code: 'UPSTREAM' }, 503),
    );
    await purchaseArea(quote(), 'Guest room');
    const pending = useAreas.getState().pending;
    expect(await reconcileAreaPurchase()).toContain('No result yet');
    expect(useAreas.getState().pending).toEqual(pending);
  });
  it('clears a definitive rejection so a new quote must be confirmed', async () => {
    mockHttp(() => apiError('area_quote_changed'));
    expect(await purchaseArea(quote(), 'Guest room')).toContain('confirm again');
    expect(useAreas.getState().pending).toBeNull();
    expect(readPendingPurchase(makeProfile().id, makeRoom().id)).toBeNull();
  });
  it.each([401, 403, 408, 429, 503])(
    'retains an unknown purchase when its retry fails at an auth/gateway boundary (%s)',
    async (status) => {
      let first = true;
      mockHttp(() => {
        if (first) {
          first = false;
          return apiError('Response lost upstream', 503);
        }
        return apiError('JWT expired or gateway unavailable', status);
      });
      await purchaseArea(quote(), 'Guest room');
      const pending = useAreas.getState().pending!;
      await retryAreaPurchase();
      expect(useAreas.getState().pending).toEqual(pending);
      expect(readPendingPurchase(pending.userId, pending.houseId)).toEqual(pending);
    },
  );
  it('ignores a late quote after an account/house context change', async () => {
    const pending = deferred<Response>();
    mockHttp(() => pending.promise);
    const request = fetchAreaQuote('bedroom');
    useAreas.setState({ scopeId: 'new-login' });
    pending.resolve(jsonResponse(quote()));
    await expect(request).rejects.toThrow('Reconnect');
  });
  it('does not apply an old account’s purchase result to another account', async () => {
    const pending = deferred<Response>();
    mockHttp(() => pending.promise);
    const request = purchaseArea(quote(), 'Guest room');
    const original = useAreas.getState().pending!;
    useSession.setState({ profile: makeProfile({ id: 'other-user' }) });
    useAreas.setState({ userId: 'other-user', pending: null });
    pending.resolve(jsonResponse(receipt(original.body.p_request_id)));
    await request;
    expect(useAreas.getState().userId).toBe('other-user');
    expect(useAreas.getState().activeAreaId).not.toBe(purchased.id);
  });
  it('a delayed receipt cannot clear a newer pending request', async () => {
    const response = deferred<Response>();
    mockHttp(() => response.promise);
    const request = purchaseArea(quote(), 'Guest room');
    const original = useAreas.getState().pending!;
    const newer = {
      ...original,
      body: { ...original.body, p_request_id: crypto.randomUUID(), p_name: 'New intent' },
    };
    persistPendingPurchase(newer);
    useAreas.setState({ pending: newer });
    response.resolve(jsonResponse(receipt(original.body.p_request_id)));
    await request;
    expect(useAreas.getState().pending).toEqual(newer);
    expect(readPendingPurchase(newer.userId, newer.houseId)).toEqual(newer);
  });
});

it.each(['', '   ', 'x'.repeat(41), 'Hello\nroom', '\u0085'])(
  'rejects an invalid room name: %j',
  (name) => expect(validAreaName(name)).toBe(false),
);
it('counts emoji as Unicode code points rather than UTF-16 units', () =>
  expect(validAreaName('🏠'.repeat(40))).toBe(true));
