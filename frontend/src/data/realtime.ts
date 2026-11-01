import type { RealtimeChannel } from '@supabase/supabase-js';
import { bus } from '../game/bus';
import type { MovePacket } from '../game/movement';
import type { PetsPacket } from '../game/petsNet';
import { applyItemChange, fetchItems, type Item } from './items';
import { fetchPets, onEggChange, onPetChange, usePets, type Egg, type Pet } from './pets';
import { fetchQuests, onPostInserted, onReactionChange, type QuestPost, type Reaction } from './quests';
import { useLive, type PresenceMeta } from './live';
import { refreshRoom, useSession } from './session';
import { supabase } from './supabase';
import type { Room } from './types';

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

  function teardown() {
    clearTimeout(retryTimer);
    const old = channel;
    // Detach before removing: removeChannel reports `CLOSED` synchronously when the channel can't
    // push (e.g. iOS suspended the socket), and a channel that is no longer ours must not start
    // a reconnect, which flashed "Reconnecting..." and queued a stray retry.
    channel = null;
    if (old) void supabase.removeChannel(old);
  }

  function scheduleReconnect() {
    if (stopped) return;
    useLive.setState({ connection: 'reconnecting' });
    clearTimeout(retryTimer);
    retryTimer = setTimeout(connect, Math.min(1000 * 2 ** retries++, 15000));
  }

  function connect() {
    teardown();
    if (stopped) return;
    const ch = supabase.channel(`room:${roomId}`, {
      config: { presence: { key: me.user_id }, broadcast: { self: false } },
    });
    channel = ch; // current from the start, so only this channel's statuses pass the guard below
    ch.on('presence', { event: 'sync' }, () => {
      const others = Object.entries(ch.presenceState<PresenceMeta>())
        .filter(([key]) => key !== me.user_id)
        .flatMap(([, metas]) => metas);
      useLive.setState({ partner: others[0] ?? null });
      // Keep the member list in step with what the partner is showing (name, colour, character).
      const live = others[0];
      if (live) {
        const members = useSession.getState().members;
        const known = members.find((m) => m.id === live.user_id);
        if (known && (known.display_name !== live.display_name || known.character_key !== live.character_key || known.accent_color !== live.accent_color)) {
          useSession.setState({
            members: members.map((m) =>
              m.id === live.user_id ? { ...m, display_name: live.display_name, character_key: live.character_key, accent_color: live.accent_color } : m,
            ),
          });
        }
      }
      // Someone we haven't loaded yet (they joined after us): pull the member list again.
      if (others[0] && !useSession.getState().members.some((m) => m.id === others[0].user_id)) {
        void useSession.getState().refresh();
      }
    })
      .on('broadcast', { event: 'pets' }, ({ payload }) => bus.emit('remotePets', payload as PetsPacket))
      .on('broadcast', { event: 'move' }, ({ payload }) => bus.emit('remoteMove', payload as MovePacket))
      .on(
        'postgres_changes',
        { event: 'UPDATE', schema: 'public', table: 'rooms', filter: `id=eq.${roomId}` },
        (change) => useSession.setState({ room: change.new as Room }),
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'items', filter: `room_id=eq.${roomId}` },
        (change) => {
          const row = (change.eventType === 'DELETE' ? change.old : change.new) as Partial<Item> & { id: string };
          applyItemChange(change.eventType, row);
        },
      )
      .on('postgres_changes', { event: '*', schema: 'public', table: 'pets', filter: `room_id=eq.${roomId}` }, (change) => {
        const row = (change.eventType === 'DELETE' ? change.old : change.new) as Partial<Pet> & { id: string };
        const previous = usePets.getState().pets.find((pet) => pet.id === row.id);
        onPetChange(change.eventType, row);
        // Feeding also deletes inventory. A key-only DELETE cannot match our room filter;
        // reconcile through the authenticated room-scoped read when feeding changes a pet.
        if (change.eventType === 'UPDATE' && row.last_fed_at !== previous?.last_fed_at) {
          void fetchItems(roomId);
        }
      })
      .on('postgres_changes', { event: '*', schema: 'public', table: 'eggs', filter: `room_id=eq.${roomId}` }, (change) => {
        const row = (change.eventType === 'DELETE' ? change.old : change.new) as Partial<Egg> & { id: string };
        onEggChange(change.eventType, row);
      })
      .on(
        'postgres_changes',
        { event: 'INSERT', schema: 'public', table: 'quest_posts', filter: `room_id=eq.${roomId}` },
        (change) => {
          const partner = useSession.getState().members.find((m) => m.id !== me.user_id);
          onPostInserted(change.new as QuestPost, me.user_id, partner?.display_name);
        },
      )
      .on('postgres_changes', { event: '*', schema: 'public', table: 'reactions' }, (change) => {
        const row = (change.eventType === 'DELETE' ? change.old : change.new) as Partial<Reaction>;
        onReactionChange(change.eventType, row);
      })
      .subscribe((status) => {
        if (stopped || ch !== channel) return;
        if (status === 'SUBSCRIBED') {
          retries = 0;
          useLive.setState({ connection: 'connected' });
          void ch.track(me);
          void refreshRoom(roomId);
          void fetchItems(roomId); // (re)sync everything we may have missed while disconnected
          void fetchQuests(roomId);
          void fetchPets(roomId);
        } else if (status === 'CHANNEL_ERROR' || status === 'TIMED_OUT' || status === 'CLOSED') {
          scheduleReconnect();
        }
      });
  }

  const offMove = bus.on('localMove', (packet) => {
    if (channel?.state === 'joined') void channel.send({ type: 'broadcast', event: 'move', payload: packet });
  });
  const offPets = bus.on('localPets', (packet) => {
    if (channel?.state === 'joined') void channel.send({ type: 'broadcast', event: 'pets', payload: packet });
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
    stopped = true;
    offMove();
    offPets();
    document.removeEventListener('visibilitychange', onVisible);
    teardown();
    useLive.setState({ partner: null, connection: 'connecting' });
  };
}
