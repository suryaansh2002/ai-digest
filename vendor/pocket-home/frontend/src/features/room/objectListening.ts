import { create } from 'zustand';
import { useItems } from '../../data/items';
import { useAreas } from '../../data/areas';
import { useSession } from '../../data/session';
import { canMutateHouse, houseScope } from '../../data/readiness';
import { validObjectState } from '../../data/objectContract';
import { useOnline } from '../../lib/online';
import { objectAudio, unlockAudio } from '../../lib/sound';
import { MUSIC, type MusicKey } from '../../lib/objectClips';
import { selectedMedia } from '../../game/usableObjects';
import { useEdit } from '../decorate/editStore';

type Listening = {
  item: string | null;
  track: MusicKey | null;
  status: 'idle' | 'preparing' | 'ready' | 'listening' | 'unavailable';
  message: string;
};
const idle: Listening = {
  item: null,
  track: null,
  status: 'idle',
  message: 'Not listening on this phone',
};
export const useObjectListening = create<Listening>(() => idle);
let generation = 0;
let consent: {
  item: string;
  track: MusicKey;
  version: number;
  scope: string;
  audioScope: number;
} | null = null;
const scope = () => `${houseScope()}:${useAreas.getState().viewEpoch}`;

function candidate(id: string) {
  const item = useItems.getState().items.find((x) => x.id === id);
  if (
    !canMutateHouse() ||
    !useOnline.getState().online ||
    useEdit.getState().editing ||
    document.visibilityState === 'hidden' ||
    !!useItems.getState().unconfirmed[id] ||
    !item ||
    !item.is_placed ||
    item.area_id !== useAreas.getState().activeAreaId ||
    item.item_key !== 'record_player' ||
    !validObjectState(item, true) ||
    !item.is_on
  )
    return null;
  const track = selectedMedia(item) as MusicKey;
  return Object.hasOwn(MUSIC, track) ? { item, track } : null;
}
export function stopObjectListening() {
  generation++;
  consent = null;
  objectAudio.stop();
  useObjectListening.setState(idle);
}
/** A cold decode prepares a later tap. It never schedules surprise playback. */
export async function listenToObject(id: string) {
  const value = candidate(id);
  if (!value) return;
  stopObjectListening();
  unlockAudio();
  const token = generation,
    view = scope(),
    audioScope = objectAudio.captureScope();
  const clip = MUSIC[value.track];
  if (objectAudio.ready(clip) && objectAudio.start(clip, audioScope)) {
    consent = {
      item: id,
      track: value.track,
      version: value.item.state_version!,
      scope: view,
      audioScope,
    };
    useObjectListening.setState({
      item: id,
      track: value.track,
      status: 'listening',
      message: `Listening to ${value.track} on this phone`,
    });
    return;
  }
  useObjectListening.setState({
    item: id,
    track: value.track,
    status: 'preparing',
    message: 'Preparing sound…',
  });
  const ready = await objectAudio.prepare(clip);
  const latest = candidate(id);
  if (
    token !== generation ||
    view !== scope() ||
    audioScope !== objectAudio.captureScope() ||
    !latest ||
    // This only prepares another explicit tap. A canonical default -> named
    // default save can advance the revision without changing the decoded clip.
    latest.track !== value.track
  )
    return;
  useObjectListening.setState({
    status: ready ? 'ready' : 'unavailable',
    message: ready
      ? 'Sound ready — tap Listen here.'
      : 'Sound unavailable. Tap Listen here to try again.',
  });
}
/** Only an already-listening phone follows confirmed track changes. */
export function reconcileObjectListening() {
  const intent = consent;
  const state = useObjectListening.getState();
  if (!intent) {
    if (state.item) {
      const value = candidate(state.item);
      if (!value || value.track !== state.track) stopObjectListening();
    }
    return;
  }
  const value = candidate(intent.item);
  if (!value || scope() !== intent.scope || objectAudio.captureScope() !== intent.audioScope) {
    stopObjectListening();
    return;
  }
  if (value.track === intent.track) {
    intent.version = value.item.state_version!;
    return;
  }
  const token = ++generation;
  intent.track = value.track;
  intent.version = value.item.state_version!;
  objectAudio.stop();
  useObjectListening.setState({
    track: value.track,
    status: 'preparing',
    message: 'Changing this phone’s track…',
  });
  void objectAudio.prepare(MUSIC[value.track]).then((ready) => {
    const latest = candidate(intent.item);
    if (
      token !== generation ||
      consent !== intent ||
      scope() !== intent.scope ||
      !latest ||
      latest.item.state_version !== intent.version ||
      latest.track !== intent.track ||
      objectAudio.captureScope() !== intent.audioScope
    )
      return;
    if (ready && objectAudio.start(MUSIC[intent.track], intent.audioScope))
      useObjectListening.setState({
        status: 'listening',
        message: `Listening to ${intent.track} on this phone`,
      });
    else {
      consent = null;
      useObjectListening.setState({
        status: 'unavailable',
        message: 'Sound unavailable. Tap Listen here to try again.',
      });
    }
  });
}
/** Owned by the Room controls mount; teardown invalidates all asynchronous work. */
export function attachObjectListening() {
  const cleanups = [
    useItems.subscribe(reconcileObjectListening),
    useAreas.subscribe((next, old) => {
      if (
        next.viewEpoch !== old.viewEpoch ||
        next.activeAreaId !== old.activeAreaId ||
        next.scopeId !== old.scopeId
      )
        stopObjectListening();
    }),
    useSession.subscribe(reconcileObjectListening),
    useOnline.subscribe(reconcileObjectListening),
    useEdit.subscribe(reconcileObjectListening),
    objectAudio.onReset(stopObjectListening),
  ];
  const hide = () => {
    if (document.visibilityState === 'hidden') stopObjectListening();
  };
  document.addEventListener('visibilitychange', hide);
  return () => {
    cleanups.forEach((off) => off());
    document.removeEventListener('visibilitychange', hide);
    stopObjectListening();
  };
}
