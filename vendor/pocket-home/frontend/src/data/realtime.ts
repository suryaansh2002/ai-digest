import type { RealtimeChannel } from '@supabase/supabase-js';
import { bus } from '../game/bus';
import type { MovePacket } from '../game/movement';
import { acceptPetFx, type PetFx, type PetsPacket } from '../game/petsNet';
import { applyItemChange, fetchItems, type Item } from './items';
import { fetchPets, onEggChange, onPetChange, usePets, type Egg, type Pet } from './pets';
import {
  fetchGames,
  flushPending,
  onScoreChange,
  onSessionChange,
  type GameScore,
  type GameSession,
} from './games';
import {
  fetchQuests,
  onPostInserted,
  onReactionChange,
  type QuestPost,
  type Reaction,
} from './quests';
import { useLive, type PresenceMeta } from './live';
import { refreshRoom, useSession } from './session';
import { acceptFurnitureRoom } from './furnitureContract';
import { supabase } from './supabase';
import type { Room } from './types';
import { loadAreas, useAreas } from './areas';
import { reconcileAreaPurchase } from './areaPurchases';
import { scheduleArrival } from './arrival';
import { startFurnitureSession } from './furniturePoses';
import { startTogether } from './together';

/**
 * One channel per room: presence (who's online), broadcast `move` (avatar positions) and
 * Postgres changes for the room row (coins, streak, wall/floor). Returns a stop function.
 * iOS suspends sockets in the background, so we rebuild the channel when the app returns.
 */
export function startRealtime(roomId: string, me: PresenceMeta) {
  let channel: RealtimeChannel | null = null;
  let stopped = false;
  let retries = 0;
  let retryTimer: ReturnType<typeof setTimeout> | undefined;
  let cancelArrival: (() => void) | undefined;
  let furniture: ReturnType<typeof startFurnitureSession> | null = null;
  let stopTogether: (() => void) | null = null;
  let trackPresence = () => {};
  let trackTimer: ReturnType<typeof setTimeout> | undefined;
  const scope = () =>
    !stopped &&
    useSession.getState().room?.id === roomId &&
    useSession.getState().profile?.id === me.user_id &&
    !useSession.getState().fromSnapshot;
  const presence = (): PresenceMeta => ({
    ...me,
    area_id: useAreas.getState().activeAreaId,
    view_epoch: useAreas.getState().viewEpoch,
    ...furniture?.presence(),
  });
  let areaSync: Promise<void> | null = null;
  let areaSyncAgain = false;
  const resyncAreas = (): Promise<void> => {
    if (areaSync) {
      areaSyncAgain = true;
      return areaSync;
    }
    areaSync = (async () => {
      do {
        areaSyncAgain = false;
        const room = useSession.getState().room;
        if (
          scope() &&
          navigator.onLine !== false &&
          room &&
          (await loadAreas(room, me.user_id)) &&
          scope()
        ) {
          await reconcileAreaPurchase();
        }
      } while (areaSyncAgain && scope());
    })().finally(() => {
      areaSync = null;
    });
    return areaSync;
  };

  function teardown() {
    clearTimeout(retryTimer);
    clearTimeout(trackTimer);
    trackTimer = undefined;
    furniture?.stop();
    furniture = null;
    stopTogether?.();
    stopTogether = null;
    trackPresence = () => {};
    const old = channel;
    // Detach before removing: removeChannel reports `CLOSED` synchronously when the channel can't
    // push (e.g. iOS suspended the socket), and a channel that is no longer ours must not start
    // a reconnect, which flashed "Reconnecting..." and queued a stray retry.
    channel = null;
    if (old) void supabase.removeChannel(old);
  }

  function scheduleReconnect() {
    if (stopped) return;
    useLive.setState({ connection: 'reconnecting', partner: null });
    clearTimeout(retryTimer);
    retryTimer = setTimeout(connect, Math.min(1000 * 2 ** retries++, 15000));
  }

  function connect() {
    teardown();
    if (stopped || !scope()) return;
    useLive.setState({ connection: 'connecting', partner: null });
    const ch = supabase.channel(`room:${roomId}`, {
      config: { presence: { key: me.user_id }, broadcast: { self: false } },
    });
    channel = ch; // current from the start, so only this channel's statuses pass the guard below
    const current = () => scope() && ch === channel;
    let tracking = false,
      again = false;
    let lastTrackAt = -Infinity;
    let lastTracked = '';
    let synced = false;
    trackPresence = () => {
      if (!current() || !synced || ch.state !== 'joined') return;
      if (tracking) {
        again = true;
        return;
      }
      if (trackTimer !== undefined) return;
      const delay = Math.max(0, 1000 - (Date.now() - lastTrackAt));
      if (delay) {
        trackTimer = setTimeout(() => {
          trackTimer = undefined;
          trackPresence();
        }, delay);
        return;
      }
      const next = presence();
      const signature = JSON.stringify(next);
      if (signature === lastTracked) return;
      tracking = true;
      again = false;
      lastTrackAt = Date.now();
      lastTracked = signature;
      // Presence is a late-join checkpoint, not a movement stream. Coalesce the
      // latest state to at most once/second; pose broadcasts still leave immediately.
      void Promise.resolve(ch.track(next))
        .catch(() => {
          if (current()) scheduleReconnect();
        })
        .finally(() => {
          tracking = false;
          if (again && current()) trackPresence();
        });
    };
    furniture = startFurnitureSession({
      user: me.user_id,
      house: roomId,
      current,
      track: () => trackPresence(),
      send: (message) => {
        if (current() && ch.state === 'joined')
          void ch.send({ type: 'broadcast', event: 'furniture', payload: message });
      },
    });
    stopTogether = startTogether({ user: me.user_id, house: roomId, current });
    let memberRefresh: Promise<void> | null = null;
    ch.on('presence', { event: 'sync' }, () => {
      if (!current()) return;
      furniture?.sync(ch.presenceState<PresenceMeta>());
      const others = Object.entries(ch.presenceState<PresenceMeta>())
        .filter(([key]) => key !== me.user_id)
        .flatMap(([, metas]) => metas);
      useLive.setState({ partner: others[0] ?? null });
      // Keep the member list in step with what the partner is showing (name, colour, character).
      const live = others[0];
      if (live) {
        const members = useSession.getState().members;
        const known = members.find((m) => m.id === live.user_id);
        if (
          known &&
          (known.display_name !== live.display_name ||
            known.character_key !== live.character_key ||
            known.accent_color !== live.accent_color)
        ) {
          useSession.setState({
            members: members.map((m) =>
              m.id === live.user_id
                ? {
                    ...m,
                    display_name: live.display_name,
                    character_key: live.character_key,
                    accent_color: live.accent_color,
                  }
                : m,
            ),
          });
        }
      }
      // Someone we haven't loaded yet (they joined after us): pull the member list again.
      if (
        others[0] &&
        !memberRefresh &&
        !useSession.getState().members.some((m) => m.id === others[0].user_id)
      ) {
        memberRefresh = useSession
          .getState()
          .refresh()
          .finally(() => {
            memberRefresh = null;
          });
      }
    })
      .on('broadcast', { event: 'furniture' }, ({ payload }) => {
        if (current()) furniture?.receive(payload);
      })
      .on('broadcast', { event: 'pets' }, ({ payload }) => {
        if (!current()) return;
        const packet = payload as PetsPacket | null;
        const peer = useLive.getState().partner;
        const living = useAreas.getState().livingAreaId;
        const legacy = !useSession.getState().room?.area_expansion_enabled;
        if (
          packet &&
          Number.isFinite(packet.t) &&
          Array.isArray(packet.pets) &&
          packet.host === peer?.user_id &&
          (packet.area_id === living || (legacy && packet.area_id === undefined))
        )
          bus.emit('remotePets', packet);
      })
      .on('broadcast', { event: 'pet-fx' }, ({ payload }) => {
        if (!current()) return;
        const fx = payload as PetFx | null;
        const legacy = !useSession.getState().room?.area_expansion_enabled;
        if (
          acceptPetFx(
            fx,
            useLive.getState().partner?.user_id,
            useAreas.getState().livingAreaId,
            legacy,
          )
        )
          bus.emit('remotePetFx', fx);
      })
      .on('broadcast', { event: 'move' }, ({ payload }) => {
        if (current()) bus.emit('remoteMove', payload as MovePacket);
      })
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'areas', filter: `room_id=eq.${roomId}` },
        () => {
          if (current()) void resyncAreas();
        },
      )
      .on(
        'postgres_changes',
        { event: 'UPDATE', schema: 'public', table: 'rooms', filter: `id=eq.${roomId}` },
        (change) => {
          if (!current()) return;
          const previous = useSession.getState().room;
          if (!acceptFurnitureRoom(change.new as Room, previous)) return;
          useSession.setState({ room: change.new as Room });
          const next = change.new as Room;
          if (
            previous?.area_expansion_enabled !== next.area_expansion_enabled ||
            previous.house_type_key !== next.house_type_key ||
            previous.house_type_version !== next.house_type_version
          )
            void resyncAreas();
        },
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'items', filter: `room_id=eq.${roomId}` },
        (change) => {
          if (!current()) return;
          const row = (change.eventType === 'DELETE' ? change.old : change.new) as Partial<Item> & {
            id: string;
          };
          if (row.room_id && row.room_id !== roomId) return;
          applyItemChange(change.eventType, row);
        },
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'pets', filter: `room_id=eq.${roomId}` },
        (change) => {
          if (!current()) return;
          const row = (change.eventType === 'DELETE' ? change.old : change.new) as Partial<Pet> & {
            id: string;
          };
          const previous = usePets.getState().pets.find((pet) => pet.id === row.id);
          onPetChange(change.eventType, row);
          // Feeding also deletes inventory. A key-only DELETE cannot match our room filter;
          // reconcile through the authenticated room-scoped read when feeding changes a pet.
          if (change.eventType === 'UPDATE' && row.last_fed_at !== previous?.last_fed_at) {
            void fetchItems(roomId);
          }
        },
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'eggs', filter: `room_id=eq.${roomId}` },
        (change) => {
          if (!current()) return;
          const row = (change.eventType === 'DELETE' ? change.old : change.new) as Partial<Egg> & {
            id: string;
          };
          onEggChange(change.eventType, row);
        },
      )
      .on(
        'postgres_changes',
        { event: 'INSERT', schema: 'public', table: 'quest_posts', filter: `room_id=eq.${roomId}` },
        (change) => {
          if (!current()) return;
          const partner = useSession.getState().members.find((m) => m.id !== me.user_id);
          onPostInserted(change.new as QuestPost, me.user_id, partner?.display_name);
        },
      )
      .on('postgres_changes', { event: '*', schema: 'public', table: 'reactions' }, (change) => {
        if (!current()) return;
        const row = (change.eventType === 'DELETE' ? change.old : change.new) as Partial<Reaction>;
        onReactionChange(change.eventType, row);
      })
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'game_sessions', filter: `room_id=eq.${roomId}` },
        (change) => {
          const row = (
            change.eventType === 'DELETE' ? change.old : change.new
          ) as Partial<GameSession> & { id: string };
          onSessionChange(change.eventType, row);
        },
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'game_scores', filter: `room_id=eq.${roomId}` },
        (change) => {
          const row = (
            change.eventType === 'DELETE' ? change.old : change.new
          ) as Partial<GameScore> & { id: string };
          onScoreChange(change.eventType, row);
        },
      )
      .subscribe((status) => {
        if (!current()) return;
        if (status === 'SUBSCRIBED') {
          retries = 0;
          useLive.setState({ connection: 'connected' });
          // Tell my partner I am home, after presence has had a moment to show whether they already are.
          cancelArrival?.();
          cancelArrival = scheduleArrival(current);
          // Do not offer a seat using the previous connection's loaded stores while
          // the fresh house/area sync is about to invalidate them.
          void Promise.all([
            refreshRoom(roomId).then(() => (current() ? resyncAreas() : undefined)),
            fetchItems(roomId),
          ]).then(() => {
            if (current()) {
              synced = true;
              furniture?.connected();
            }
          });
          void fetchQuests(roomId);
          void fetchPets(roomId);
          void fetchGames(roomId);
          void flushPending();
        } else if (status === 'CHANNEL_ERROR' || status === 'TIMED_OUT' || status === 'CLOSED') {
          scheduleReconnect();
        }
      });
  }

  const offMove = bus.on('localMove', (packet) => {
    if (
      scope() &&
      packet.area_id === useAreas.getState().activeAreaId &&
      packet.view_epoch === useAreas.getState().viewEpoch &&
      channel?.state === 'joined'
    )
      void channel.send({ type: 'broadcast', event: 'move', payload: packet });
  });
  const offPets = bus.on('localPets', (packet) => {
    if (scope() && channel?.state === 'joined')
      void channel.send({ type: 'broadcast', event: 'pets', payload: packet });
  });
  const offPetFx = bus.on('localPetFx', (fx) => {
    if (scope() && channel?.state === 'joined')
      void channel.send({ type: 'broadcast', event: 'pet-fx', payload: fx });
  });
  const offArea = useAreas.subscribe((state, previous) => {
    if (
      scope() &&
      channel?.state === 'joined' &&
      (state.activeAreaId !== previous.activeAreaId || state.viewEpoch !== previous.viewEpoch)
    )
      trackPresence();
  });

  const onVisible = () => {
    if (document.visibilityState === 'visible') {
      retries = 0;
      connect();
    }
  };
  document.addEventListener('visibilitychange', onVisible);

  connect();
  return () => {
    if (stopped) return;
    const session = useSession.getState();
    // A cached copy/sign-out still owns the departing channel's presence. An
    // already-switched account does not; its newer presence must survive.
    const owned =
      (session.profile?.id === me.user_id && session.room?.id === roomId) ||
      (!session.profile && !session.room);
    stopped = true;
    cancelArrival?.();
    offMove();
    offPets();
    offPetFx();
    offArea();
    document.removeEventListener('visibilitychange', onVisible);
    teardown();
    if (owned) useLive.setState({ partner: null, connection: 'connecting' });
  };
}
