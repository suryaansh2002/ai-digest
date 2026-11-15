import { create } from 'zustand';
import { stopEditing } from '../features/decorate/editStore';
import { supabase } from './supabase';
import { readPendingPurchase } from './pendingAreaPurchase';
import { areaStyleContract, retainNewerAreaStyle } from './areaThemeContract';
import type { Area, AreaTemplate, HouseRule, HouseType, PendingAreaPurchase, Room } from './types';

export type AreaState = {
  houseId: string | null;
  userId: string | null;
  areas: Area[];
  templates: AreaTemplate[];
  rules: HouseRule[];
  policy: HouseType | null;
  activeAreaId: string | null;
  livingAreaId: string | null;
  status: 'idle' | 'loading' | 'ready' | 'error' | 'legacy';
  complete: boolean;
  error: string | null;
  viewEpoch: string;
  requestId: string | null;
  pending: PendingAreaPurchase | null;
  purchaseBusy: boolean;
  purchaseMessage: string | null;
  expansionEnabled: boolean;
  scopeId: string;
};
const initial: AreaState = {
  houseId: null,
  userId: null,
  areas: [],
  templates: [],
  rules: [],
  policy: null,
  activeAreaId: null,
  livingAreaId: null,
  status: 'idle',
  complete: false,
  error: null,
  viewEpoch: '',
  requestId: null,
  pending: null,
  purchaseBusy: false,
  purchaseMessage: null,
  expansionEnabled: false,
  scopeId: '',
};
export const useAreas = create<AreaState>(() => ({ ...initial }));
const selectionKey = (uid: string, house: string) => `pocket-home.selected-area.${uid}.${house}`;

export function clearAreas() {
  stopEditing();
  useAreas.setState({ ...initial });
}
function savedSelection(user: string, house: string) {
  try {
    return localStorage.getItem(selectionKey(user, house));
  } catch {
    return null;
  }
}
export function selectArea(id: string): boolean {
  const state = useAreas.getState();
  if (!state.areas.some((a) => a.id === id) || !state.houseId || !state.userId) return false;
  if (!state.expansionEnabled && id !== state.livingAreaId) return false;
  if (id !== state.activeAreaId) {
    stopEditing();
    useAreas.setState({ activeAreaId: id, viewEpoch: crypto.randomUUID() });
  }
  try {
    localStorage.setItem(selectionKey(state.userId, state.houseId), id);
  } catch {
    /* device preference only */
  }
  return true;
}

/** Cursors avoid offset shifts and never assume a four/six-room house. */
export async function readAreaPages(houseId: string, pageSize = 100): Promise<Area[]> {
  const result = new Map<string, Area>();
  let cursor: Area | undefined;
  for (;;) {
    let query = supabase
      .from('areas')
      .select('*')
      .eq('room_id', houseId)
      .order('created_at')
      .order('id')
      .limit(pageSize);
    if (cursor)
      query = query.or(
        `created_at.gt.${cursor.created_at},and(created_at.eq.${cursor.created_at},id.gt.${cursor.id})`,
      );
    const { data, error } = await query;
    if (error) throw error;
    if (
      !Array.isArray(data) ||
      data.some(
        (a) =>
          a.room_id !== houseId ||
          typeof a.id !== 'string' ||
          !Number.isFinite(Date.parse(a.created_at)),
      )
    )
      throw new Error('Invalid room metadata');
    const page = data as Area[];
    for (const area of page) result.set(area.id, area);
    if (page.length < pageSize) return [...result.values()];
    const last = page.at(-1)!;
    if (cursor?.id === last.id) throw new Error('Room pagination did not advance');
    cursor = last;
  }
}

export function validAreaContext(
  areas: Area[],
  policy: HouseType,
  rules: HouseRule[],
  room: Room,
): boolean {
  if (
    policy.key !== room.house_type_key ||
    policy.version !== room.house_type_version ||
    !Number.isInteger(policy.max_total_rooms) ||
    policy.max_total_rooms < areas.length ||
    !areas.length
  )
    return false;
  if (new Set(areas.map((a) => a.id)).size !== areas.length) return false;
  for (const area of areas) {
    const rule = rules.find((r) => r.template_key === area.template_key);
    if (
      area.room_id !== room.id ||
      !rule ||
      rule.house_type_key !== policy.key ||
      rule.house_type_version !== policy.version ||
      (area.starter_slot !== null &&
        (!Number.isInteger(area.starter_slot) ||
          area.starter_slot < 1 ||
          area.starter_slot > rule.starter_count))
    )
      return false;
  }
  for (const rule of rules) {
    if (
      rule.house_type_key !== policy.key ||
      rule.house_type_version !== policy.version ||
      !Number.isInteger(rule.starter_count) ||
      !Number.isInteger(rule.max_count) ||
      rule.starter_count < 0 ||
      rule.max_count < rule.starter_count
    )
      return false;
    const matching = areas.filter((a) => a.template_key === rule.template_key);
    if (matching.length > rule.max_count) return false;
    for (let slot = 1; slot <= rule.starter_count; slot++)
      if (matching.filter((a) => a.starter_slot === slot).length !== 1) return false;
  }
  return areas.filter((a) => a.template_key === 'living_room' && a.starter_slot === 1).length === 1;
}

let inFlight: { key: string; requestId: string; promise: Promise<boolean> } | null = null;
export function loadAreas(room: Room, userId: string): Promise<boolean> {
  const key = `${userId}:${room.id}:${room.house_type_key}:${room.house_type_version}:${room.area_expansion_enabled}`;
  if (inFlight?.key === key && inFlight.requestId === useAreas.getState().requestId)
    return inFlight.promise;
  const requestId = crypto.randomUUID();
  const promise = performLoad(room, userId, requestId);
  inFlight = { key, requestId, promise };
  const done = () => {
    if (inFlight?.requestId === requestId) inFlight = null;
  };
  void promise.then(done, done);
  return promise;
}
async function performLoad(room: Room, userId: string, requestId: string): Promise<boolean> {
  const previous = useAreas.getState();
  const same = previous.houseId === room.id && previous.userId === userId;
  if (!same) clearAreas();
  useAreas.setState({
    houseId: room.id,
    userId,
    requestId,
    scopeId: same ? previous.scopeId : crypto.randomUUID(),
    status: 'loading',
    complete: false,
    error: null,
  });
  const current = () => useAreas.getState().requestId === requestId;
  try {
    // The client can reach people before the database migration is applied. Such a room carries no house
    // columns at all (absent, which is different from empty). Show the house read-only instead of failing,
    // so nothing looks lost; the rooms load normally once the database is updated and the app reloads.
    if (
      room.house_type_key === undefined &&
      room.house_type_version === undefined &&
      room.area_expansion_enabled === undefined
    ) {
      if (!current()) return false;
      useAreas.setState({
        status: 'legacy',
        complete: false,
        error: null,
        viewEpoch: 'legacy',
        activeAreaId: null,
        livingAreaId: null,
        expansionEnabled: false,
      });
      return true;
    }
    if (!room.house_type_key || !room.house_type_version)
      throw new Error('House schema needs updating');
    const [areas, templateRows, policyRow, ruleRows] = await Promise.all([
      readAreaPages(room.id),
      supabase.from('area_templates').select('*').order('display_order'),
      supabase
        .from('house_types')
        .select('*')
        .eq('key', room.house_type_key)
        .eq('version', room.house_type_version)
        .single(),
      supabase
        .from('house_type_rooms')
        .select('*')
        .eq('house_type_key', room.house_type_key)
        .eq('house_type_version', room.house_type_version),
    ]);
    if (!current()) return false;
    if (
      templateRows.error ||
      policyRow.error ||
      ruleRows.error ||
      !policyRow.data ||
      !ruleRows.data
    )
      throw new Error('Cannot load room rules');
    const policy = policyRow.data as HouseType;
    const rules = ruleRows.data as HouseRule[];
    if (!validAreaContext(areas, policy, rules, room)) throw new Error('Incomplete room metadata');
    if (areas.some((area) => areaStyleContract(room, area).status === 'invalid'))
      throw new Error('Incomplete room styles');
    const livingAreaId = areas.find(
      (a) => a.template_key === 'living_room' && a.starter_slot === 1,
    )!.id;
    // A metadata refresh must preserve a room chosen while the request was in flight.
    const latest = useAreas.getState();
    const preferred = same ? latest.activeAreaId : savedSelection(userId, room.id);
    const activeAreaId =
      room.area_expansion_enabled && areas.some((a) => a.id === preferred)
        ? preferred!
        : livingAreaId;
    const viewEpoch =
      same && latest.activeAreaId === activeAreaId ? latest.viewEpoch : crypto.randomUUID();
    if (latest.activeAreaId !== activeAreaId) stopEditing();
    useAreas.setState({
      areas: areas.map((area) =>
        retainNewerAreaStyle(
          room,
          area,
          latest.areas.find((old) => old.id === area.id),
        ),
      ),
      templates: templateRows.data as AreaTemplate[],
      policy,
      rules,
      livingAreaId,
      activeAreaId,
      viewEpoch,
      status: 'ready',
      complete: true,
      pending: readPendingPurchase(userId, room.id),
      expansionEnabled: room.area_expansion_enabled,
      error: null,
    });
    return true;
  } catch {
    if (current())
      useAreas.setState({
        status: 'error',
        complete: false,
        error: "Couldn't load your rooms. Try again.",
      });
    return false;
  }
}
