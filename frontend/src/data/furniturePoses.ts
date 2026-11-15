import { create } from 'zustand';
import {
  FurnitureCoordinator,
  seatClaim,
  type SeatClaim,
  type SeatMember,
  type SeatMessage,
  type SeatSnapshot,
  type SeatTarget,
} from '../game/furnitureProtocol';
import { furnitureGeometry } from '../game/furnitureSpots';
import { useItems, itemBusy } from './items';
import { useSession } from './session';
import { useAreas } from './areas';
import { useLive, type PresenceMeta } from './live';

const empty: SeatSnapshot = {
  ready: false,
  reason: 'Connecting furniture interactions…',
  claims: [],
  local: null,
  waiting: false,
  error: null,
  term: '',
};
export const useFurniturePoses = create<SeatSnapshot & { connection: string | null }>(() => ({
  ...empty,
  connection: null,
}));
let current: FurnitureCoordinator | null = null;
export const requestFurniturePose = (target: SeatTarget) => current?.request(target) ?? false;
export const confirmFurniturePose = () => current?.arrive();
export const releaseFurniturePose = (
  expected?: SeatTarget,
  seq?: number,
  connection?: string | null,
) => {
  if (!connection || current?.id === connection) current?.cancel(expected, seq);
};

export function startFurnitureSession(options: {
  user: string;
  house: string;
  current: () => boolean;
  send: (message: SeatMessage) => void;
  track: () => void;
}) {
  const connection = crypto.randomUUID();
  let stopped = false;
  let connected = false;
  let rawMembers: Record<string, PresenceMeta[]> = {};
  const readyData = () => {
    const s = useSession.getState(),
      a = useAreas.getState();
    return (
      connected &&
      useLive.getState().connection === 'connected' &&
      options.current() &&
      s.profile?.id === options.user &&
      s.room?.id === options.house &&
      !s.fromSnapshot &&
      useItems.getState().loaded &&
      a.houseId === options.house &&
      a.userId === options.user &&
      (['ready', 'legacy'].includes(a.status) ||
        (a.status === 'loading' &&
          a.areas.some((area) => area.id === a.activeAreaId && area.room_id === options.house))) &&
      document.visibilityState !== 'hidden' &&
      navigator.onLine !== false
    );
  };
  const valid = (claim: SeatClaim) => {
    const item = useItems
      .getState()
      .items.find((item) => item.id === claim.item && item.room_id === options.house);
    const geometry = item && !itemBusy(item.id) ? furnitureGeometry(item) : null;
    return (
      !!geometry &&
      item!.area_id === claim.area &&
      geometry.fingerprint === claim.placement &&
      geometry.spots.some((spot) => spot.id === claim.spot)
    );
  };
  const coordinator = new FurnitureCoordinator(connection, options.user, {
    now: () => performance.now(),
    send: (message) => {
      if (!stopped && connected && options.current()) options.send(message);
    },
    valid,
    changed: (snapshot) => {
      if (stopped || current !== coordinator) return;
      useFurniturePoses.setState({ ...snapshot, connection });
    },
  });
  current = coordinator;
  useFurniturePoses.setState({ ...empty, connection });
  const presence = () => ({
    furniture_version: 1,
    furniture_connection: connection,
    // Presence describes the connected writer, not transient HTTP refresh state.
    // Local readiness still gates requests; lifecycle cancellation uses Broadcast.
    furniture_active: true,
    furniture_claim:
      coordinator.snapshot().local?.phase === 'posed' ? coordinator.snapshot().local : null,
  });
  function reconcile() {
    if (stopped || !connected) return;
    const known = new Set(useSession.getState().members.map((member) => member.id));
    known.add(options.user);
    const members: SeatMember[] = [];
    for (const [key, metas] of Object.entries(rawMembers))
      for (const [index, meta] of metas.entries()) {
        if (!meta || meta.user_id !== key) continue;
        if (!known.has(meta.user_id)) {
          // A just-joined partner is visible before its membership refresh finishes.
          // Do not briefly elect ourselves alone and accept an immediately invalidated request.
          members.push({
            connection: `unknown:${key}:${index}`,
            user: key,
            version: 0,
            active: true,
            area: null,
            epoch: '',
          });
          continue;
        }
        const id =
          typeof meta.furniture_connection === 'string' &&
          meta.furniture_connection.length > 0 &&
          meta.furniture_connection.length <= 256
            ? meta.furniture_connection
            : `legacy:${key}:${index}`;
        const me = id === connection;
        const own = presence();
        const claim = me
          ? own.furniture_claim
          : seatClaim(meta.furniture_claim)
            ? meta.furniture_claim
            : null;
        members.push({
          connection: id,
          user: key,
          version: me ? 1 : (meta.furniture_version ?? 0),
          active: me ? readyData() : meta.furniture_active !== false,
          area: me ? useAreas.getState().activeAreaId : (meta.area_id ?? null),
          epoch: me ? useAreas.getState().viewEpoch : (meta.view_epoch ?? ''),
          claim,
        });
      }
    coordinator.setMembers(members);
  }
  const refresh = () => {
    if (stopped) return;
    if (!readyData()) coordinator.cancel();
    reconcile();
    coordinator.tick();
  };
  const offItems = useItems.subscribe(refresh);
  const offAreas = useAreas.subscribe((next, old) => {
    if (next.activeAreaId !== old.activeAreaId || next.viewEpoch !== old.viewEpoch)
      coordinator.cancel();
    refresh();
  });
  const offSession = useSession.subscribe(refresh);
  const offLive = useLive.subscribe(refresh);
  const onVisibility = () => refresh();
  document.addEventListener('visibilitychange', onVisibility);
  window.addEventListener('offline', refresh);
  window.addEventListener('online', refresh);
  const timer = setInterval(() => {
    if (!stopped && connected) coordinator.tick();
  }, 250);
  return {
    presence,
    connected: () => {
      connected = true;
      coordinator.setConnected(true);
      refresh();
      options.track();
    },
    sync: (members: Record<string, PresenceMeta[]>) => {
      rawMembers = members;
      reconcile();
    },
    receive: (message: unknown) => coordinator.receive(message),
    stop: () => {
      if (stopped) return;
      stopped = true;
      connected = false;
      clearInterval(timer);
      offItems();
      offAreas();
      offSession();
      offLive();
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('offline', refresh);
      window.removeEventListener('online', refresh);
      coordinator.setConnected(false);
      if (current === coordinator) {
        current = null;
        useFurniturePoses.setState({ ...empty, connection: null });
      }
    },
  };
}
