import { create } from 'zustand';
import {
  areaStyleContract,
  createAreaStyleDraft,
  styleDraftMatches,
  retainNewerAreaStyle,
  resolveAreaStyle,
  type AreaStyle,
  type AreaStyleDraft,
} from './areaThemeContract';
import { loadAreas, useAreas } from './areas';
import { canMutateHouse } from './readiness';
import { useSession } from './session';
import { supabase } from './supabase';
import { useOnline } from '../lib/online';
import { stopEditing, useEdit } from '../features/decorate/editStore';
import type { Area } from './types';

type StyleState = { draft: AreaStyleDraft | null; request: string | null; error: string | null };
export const useAreaStyles = create<StyleState>(() => ({
  draft: null,
  request: null,
  error: null,
}));
const scope = () => ({
  userId: useSession.getState().profile?.id ?? '',
  scopeId: useAreas.getState().scopeId,
  viewEpoch: useAreas.getState().viewEpoch,
});
export function styleContext() {
  const session = useSession.getState(),
    areas = useAreas.getState();
  return { room: session.room, area: areas.areas.find((a) => a.id === areas.activeAreaId) ?? null };
}
export function cancelAreaStyle() {
  useAreaStyles.setState({ draft: null, request: null, error: null });
}
export function currentAreaStyle(): AreaStyle {
  const { room, area } = styleContext(),
    draft = useAreaStyles.getState().draft;
  return draft && room && area && styleDraftMatches(draft, scope(), room, area)
    ? draft
    : resolveAreaStyle(room, area);
}
function ownsDraft(draft: AreaStyleDraft) {
  const s = scope(),
    a = useAreas.getState();
  return (
    draft.userId === s.userId &&
    draft.scopeId === s.scopeId &&
    draft.viewEpoch === s.viewEpoch &&
    draft.houseId === a.houseId &&
    draft.houseId === useSession.getState().room?.id &&
    draft.userId === a.userId &&
    draft.areaId === a.activeAreaId
  );
}
export function canStyleArea() {
  const { room, area } = styleContext(),
    a = useAreas.getState();
  return (
    !!room &&
    !!area &&
    canMutateHouse(room.id) &&
    (a.expansionEnabled || area.id === a.livingAreaId) &&
    areaStyleContract(room, area).status === 'modern'
  );
}
export function chooseAreaStyle(patch: Partial<AreaStyle>): boolean {
  const { room, area } = styleContext(),
    state = useAreaStyles.getState();
  if (!room || !area || state.request || !canStyleArea()) return false;
  const confirmed = areaStyleContract(room, area);
  if (confirmed.status !== 'modern') return false;
  // A partner's edit must be reviewed explicitly, never rebased by another click.
  if (state.draft && !styleDraftMatches(state.draft, scope(), room, area)) return false;
  const draft = createAreaStyleDraft(scope(), room, area, {
    ...(state.draft ?? confirmed.style),
    ...patch,
  });
  if (!draft) {
    useAreaStyles.setState({
      error:
        'This saved style includes an unavailable choice. Pick a ready-made look to replace both walls and floor.',
    });
    return false;
  }
  stopEditing();
  useAreaStyles.setState({ draft, error: null });
  return true;
}
export function reviewAreaStyle(): boolean {
  const state = useAreaStyles.getState(),
    { room, area } = styleContext();
  if (!state.draft || !ownsDraft(state.draft) || state.request || !room || !area || !canStyleArea())
    return false;
  const draft = createAreaStyleDraft(scope(), room, area, state.draft);
  if (!draft) return false;
  useAreaStyles.setState({ draft, error: null });
  return true;
}
export function areaStyleConflict() {
  const draft = useAreaStyles.getState().draft,
    { room, area } = styleContext();
  return !!draft && (!room || !area || !styleDraftMatches(draft, scope(), room, area));
}

/** Only a confirmed response can enter area storage; late replies keep their original scope. */
export async function applyAreaStyle(): Promise<'saved' | 'failed' | 'stale'> {
  const state = useAreaStyles.getState(),
    draft = state.draft,
    { room, area } = styleContext();
  if (
    !draft ||
    state.request ||
    !room ||
    !area ||
    !canStyleArea() ||
    !styleDraftMatches(draft, scope(), room, area)
  )
    return 'failed';
  const request = crypto.randomUUID(),
    controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10_000);
  useAreaStyles.setState({ request, error: null });
  const current = () => useAreaStyles.getState().request === request && ownsDraft(draft);
  try {
    const { data, error } = await supabase
      .rpc('set_area_theme', {
        p_room: draft.houseId,
        p_area: draft.areaId,
        p_wall_key: draft.wall_key,
        p_floor_key: draft.floor_key,
        p_expected_revision: draft.baseRevision,
      })
      .abortSignal(controller.signal);
    if (error) {
      if (current()) {
        if (error.message.includes('area_theme_conflict')) {
          await loadAreas(room, draft.userId);
          if (current())
            useAreaStyles.setState({
              error: 'This room changed. Review the saved style before applying your preview.',
            });
        } else
          useAreaStyles.setState({ error: "Couldn't confirm the style. You can retry or cancel." });
      }
      return current() ? 'failed' : 'stale';
    }
    const row = data as Area | null;
    const result = areaStyleContract(room, row);
    if (
      !row ||
      row.id !== draft.areaId ||
      result.status !== 'modern' ||
      row.wall_key !== draft.wall_key ||
      row.floor_key !== draft.floor_key ||
      result.style.theme_revision < draft.baseRevision ||
      result.style.theme_revision > draft.baseRevision + 1
    )
      throw new Error('Invalid style confirmation');
    const session = useSession.getState(),
      a = useAreas.getState();
    // Switching rooms doesn't undo a committed save. Reconcile the original room,
    // but never import a previous account/session's response into a new scope.
    if (
      !session.fromSnapshot &&
      session.profile?.id === draft.userId &&
      session.room?.id === draft.houseId &&
      a.scopeId === draft.scopeId
    ) {
      useAreas.setState({
        areas: a.areas.map((old) =>
          old.id === row.id ? retainNewerAreaStyle(room, { ...old, ...result.style }, old) : old,
        ),
      });
    }
    if (!current()) return 'stale';
    cancelAreaStyle();
    return 'saved';
  } catch {
    if (current())
      useAreaStyles.setState({ error: "Couldn't confirm the style. You can retry or cancel." });
    return current() ? 'failed' : 'stale';
  } finally {
    clearTimeout(timer);
    if (useAreaStyles.getState().request === request) useAreaStyles.setState({ request: null });
  }
}

/** One App-owned lifetime; subscriptions clear local intent synchronously on scope exits. */
export function startAreaStyleLifecycle() {
  const prune = () => {
    const draft = useAreaStyles.getState().draft,
      s = useSession.getState();
    if (
      draft &&
      (!ownsDraft(draft) ||
        !useOnline.getState().online ||
        s.fromSnapshot ||
        s.status !== 'ready' ||
        useEdit.getState().editing ||
        !s.room ||
        !useAreas.getState().areas.some((a) => a.id === draft.areaId) ||
        (!useAreas.getState().expansionEnabled &&
          draft.areaId !== useAreas.getState().livingAreaId))
    )
      cancelAreaStyle();
  };
  const stops = [
    useAreas.subscribe(prune),
    useSession.subscribe(prune),
    useOnline.subscribe(prune),
    useEdit.subscribe(prune),
  ];
  prune();
  return () => {
    stops.forEach((stop) => stop());
    cancelAreaStyle();
  };
}
