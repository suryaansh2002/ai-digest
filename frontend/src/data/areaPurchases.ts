import { useAreas, loadAreas, selectArea } from './areas';
import { canMutateHouse, houseScope, READ_ONLY_HINT } from './readiness';
import { refreshRoom, useSession } from './session';
import { persistPendingPurchase, removePendingPurchase } from './pendingAreaPurchase';
import { supabase } from './supabase';
import type { AreaQuote, AreaReceipt, PendingAreaPurchase } from './types';

// Policy/price rejections follow receipt lookup; invalid immutable intent cannot
// have committed. HTTP auth/rate-limit errors cannot establish either outcome.
const definiteRejections = new Set([
  'house_full',
  'area_template_limit',
  'area_template_unavailable',
  'area_quote_changed',
  'not enough coins',
  'area_expansion_not_enabled',
  'area_price_overflow',
  'invalid_area_purchase',
]);

export function explainAreaError(message: string): string {
  const messages: Record<string, string> = {
    house_full: 'Your house has reached its room limit.',
    area_template_limit: 'Your house already has the maximum number of this room type.',
    area_template_unavailable: 'This room type is unavailable.',
    area_quote_changed: 'The price or availability changed. Check the price and confirm again.',
    'not enough coins': "You don't have enough coins.",
    area_expansion_not_enabled: 'House expansion is not available yet.',
    area_request_conflict: 'This request belongs to a different purchase. Check its result first.',
    area_price_overflow: 'Another room of this type is unavailable.',
    invalid_area_purchase: 'Use a room name of 1 to 40 characters.',
    'not a member': 'Sign in and load your house again.',
  };
  return (
    messages[message] ?? 'Connection interrupted. Check the result before buying another room.'
  );
}
export function validAreaName(name: string): boolean {
  const points = Array.from(name.trim());
  return (
    points.length >= 1 &&
    points.length <= 40 &&
    points.every((char) => {
      const code = char.codePointAt(0)!;
      return code >= 32 && (code < 127 || code > 159);
    })
  );
}

export async function fetchAreaQuote(template: string): Promise<AreaQuote> {
  const a = useAreas.getState();
  const scope = houseScope();
  if (!canMutateHouse(a.houseId ?? undefined)) throw new Error(READ_ONLY_HINT);
  const { data, error } = await supabase.rpc('get_area_quote', {
    p_room: a.houseId,
    p_template: template,
  });
  if (
    scope !== houseScope() ||
    a.houseId !== useAreas.getState().houseId ||
    a.userId !== useAreas.getState().userId
  )
    throw new Error(READ_ONLY_HINT);
  if (error) throw new Error(explainAreaError(error.message));
  if (!data || data.room_id !== a.houseId || data.template_key !== template)
    throw new Error('Could not load a room price. Try again.');
  return data as AreaQuote;
}

function current(pending: PendingAreaPurchase) {
  const s = useSession.getState();
  const a = useAreas.getState();
  return (
    s.room?.id === pending.houseId &&
    s.profile?.id === pending.userId &&
    !s.fromSnapshot &&
    a.houseId === pending.houseId &&
    a.userId === pending.userId
  );
}
async function acceptReceipt(pending: PendingAreaPurchase, receipt: AreaReceipt) {
  if (
    receipt.room_id !== pending.houseId ||
    receipt.actor_id !== pending.userId ||
    receipt.request_id !== pending.body.p_request_id
  )
    throw new Error('Could not verify this purchase. Check its result again.');
  removePendingPurchase(pending);
  if (
    !current(pending) ||
    useAreas.getState().pending?.body.p_request_id !== pending.body.p_request_id
  )
    return;
  useAreas.setState({
    pending: null,
    purchaseBusy: false,
    purchaseMessage: 'Room added to your house.',
  });
  const room = useSession.getState().room!;
  await Promise.all([loadAreas(room, pending.userId), refreshRoom(room.id)]);
}

async function dispatch(pending: PendingAreaPurchase): Promise<string | null> {
  if (!canMutateHouse(pending.houseId) || !current(pending)) return READ_ONLY_HINT;
  if (useAreas.getState().purchaseBusy) return 'A purchase is already being checked.';
  useAreas.setState({ purchaseBusy: true, purchaseMessage: null });
  const viewEpoch = useAreas.getState().viewEpoch;
  try {
    const { data, error, status } = await supabase.rpc('buy_area', pending.body);
    if (error) {
      if (status >= 400 && status < 500 && definiteRejections.has(error.message)) {
        removePendingPurchase(pending);
        if (
          current(pending) &&
          useAreas.getState().pending?.body.p_request_id === pending.body.p_request_id
        )
          useAreas.setState({ pending: null });
      }
      return explainAreaError(error.message);
    }
    if (!data) return 'Check the purchase result before trying again.';
    await acceptReceipt(pending, data as AreaReceipt);
    if (
      current(pending) &&
      useAreas.getState().viewEpoch === viewEpoch &&
      useSession.getState().room?.area_expansion_enabled
    )
      selectArea((data as AreaReceipt).area_id);
    return null;
  } catch {
    return 'Connection interrupted. Check the result before buying another room.';
  } finally {
    if (
      current(pending) &&
      (!useAreas.getState().pending ||
        useAreas.getState().pending?.body.p_request_id === pending.body.p_request_id)
    )
      useAreas.setState({ purchaseBusy: false });
  }
}

export async function purchaseArea(quote: AreaQuote, name: string): Promise<string | null> {
  const s = useSession.getState(),
    a = useAreas.getState();
  if (!canMutateHouse(quote.room_id) || !s.profile || !s.room?.area_expansion_enabled)
    return READ_ONLY_HINT;
  if (a.pending) return 'Check your previous purchase before buying another room.';
  if (
    !validAreaName(name) ||
    quote.status !== 'available' ||
    quote.price === null ||
    quote.purchase_ordinal === null
  )
    return 'Check the room name and price again.';
  const pending: PendingAreaPurchase = {
    userId: s.profile.id,
    houseId: quote.room_id,
    body: {
      p_room: quote.room_id,
      p_template: quote.template_key,
      p_name: name.trim(),
      p_request_id: crypto.randomUUID(),
      p_expected_price: quote.price,
      p_expected_ordinal: quote.purchase_ordinal,
      p_pricing_version: quote.pricing_version,
      p_house_type_key: quote.house_type_key,
      p_house_type_version: quote.house_type_version,
    },
  };
  if (!persistPendingPurchase(pending))
    return 'Device storage is unavailable. Enable it before buying a room.';
  useAreas.setState({ pending });
  return dispatch(pending);
}

export async function retryAreaPurchase(): Promise<string | null> {
  const pending = useAreas.getState().pending;
  return pending ? dispatch(pending) : null;
}

/** Absence of a receipt may mean the original transaction is still in flight. */
export async function reconcileAreaPurchase(): Promise<string | null> {
  const pending = useAreas.getState().pending;
  if (!pending || !canMutateHouse(pending.houseId) || !current(pending)) return null;
  const { data, error } = await supabase
    .from('area_purchases')
    .select('*')
    .eq('room_id', pending.houseId)
    .eq('request_id', pending.body.p_request_id)
    .maybeSingle();
  if (!current(pending)) return null;
  if (error) return 'Could not check this purchase. Try checking again.';
  if (!data) return 'No result yet. Retry the same purchase when you are ready.';
  try {
    await acceptReceipt(pending, data as AreaReceipt);
    return null;
  } catch {
    return 'Could not verify this purchase. Try checking again.';
  }
}

export async function renameArea(id: string, name: string): Promise<string | null> {
  const a = useAreas.getState();
  if (!canMutateHouse() || !a.areas.some((area) => area.id === id)) return READ_ONLY_HINT;
  if (!validAreaName(name)) return 'Use a room name of 1 to 40 characters.';
  const { error } = await supabase
    .from('areas')
    .update({ name: name.trim() })
    .eq('id', id)
    .eq('room_id', a.houseId!);
  if (a.houseId !== useAreas.getState().houseId || a.userId !== useAreas.getState().userId)
    return READ_ONLY_HINT;
  if (error) return 'Could not rename this room. Try again.';
  const room = useSession.getState().room;
  if (room) await loadAreas(room, a.userId!);
  return null;
}
