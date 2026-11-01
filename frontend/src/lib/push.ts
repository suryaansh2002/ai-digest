import { apiFetch } from '../data/api';
import { env } from './env';
import { isStandalone } from './standalone';

export type PushState = 'unavailable' | 'unsupported' | 'needs-install' | 'denied' | 'off' | 'on';

const isIos = () => /iphone|ipad|ipod/i.test(navigator.userAgent);

export function supportsPush(): boolean {
  return 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
}

/** iPhone only allows web push from an installed (home-screen) app. */
export function pushBlockedUntilInstalled(): boolean {
  return isIos() && !isStandalone();
}

export function urlBase64ToUint8Array(base64: string): Uint8Array<ArrayBuffer> {
  const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4);
  const raw = atob(padded.replace(/-/g, '+').replace(/_/g, '/'));
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

async function currentSubscription(): Promise<PushSubscription | null> {
  const reg = await navigator.serviceWorker.getRegistration();
  return reg ? reg.pushManager.getSubscription() : null;
}

export async function getPushState(): Promise<PushState> {
  if (!env.vapidPublicKey) return 'unavailable';
  if (pushBlockedUntilInstalled()) return 'needs-install';
  if (!supportsPush()) return 'unsupported';
  if (Notification.permission === 'denied') return 'denied';
  if (Notification.permission === 'granted' && (await currentSubscription())) return 'on';
  return 'off';
}

/** Must be called from a tap. Throws a short, user-safe message on failure. */
export async function enablePush(): Promise<void> {
  if (!env.vapidPublicKey) throw new Error('Notifications are not set up on this server yet.');
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') throw new Error('Notifications are blocked. Allow them in your device settings.');
  const reg = await navigator.serviceWorker.ready;
  const sub =
    (await reg.pushManager.getSubscription()) ??
    (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(env.vapidPublicKey) }));
  const json = sub.toJSON();
  // apiFetch throws on a network error or timeout (e.g. the server is waking up) instead of
  // returning a response. Treat that exactly like a refusal: if the server never learned about this
  // subscription, don't keep it, or Settings would say "on" while no push can ever arrive.
  let failure: unknown = null;
  try {
    const res = await apiFetch('/v1/push/subscribe', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ endpoint: json.endpoint, keys: json.keys }),
    });
    if (!res.ok) failure = new Error(`Registration failed with status ${res.status}`);
  } catch (error) {
    failure = error;
  }
  if (failure) {
    await sub.unsubscribe().catch(() => undefined);
    throw new Error("Couldn't reach the server. Try again in a moment.", { cause: failure });
  }
}

export async function disablePush(): Promise<void> {
  const sub = await currentSubscription();
  if (!sub) return;
  // Tell the server first, but always drop the browser subscription, even if the server is asleep.
  await apiFetch('/v1/push/subscribe', {
    method: 'DELETE',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ endpoint: sub.endpoint }),
  }).catch(() => undefined);
  await sub.unsubscribe();
}
