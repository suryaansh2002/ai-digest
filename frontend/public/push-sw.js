/* global self, URL */
// Web Push handling. Loaded into the generated service worker via workbox `importScripts`.
// Payload (JSON): { title, body, url, tag }. Plain text is shown as the body.

self.addEventListener('push', (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { body: event.data ? event.data.text() : '' };
  }
  const title = data.title || 'Pocket Home';
  event.waitUntil(
    (async () => {
      // If the app is open and in view, the in-app toast already says it; don't double up.
      const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
      if (windows.some((c) => c.visibilityState === 'visible')) return;
      await self.registration.showNotification(title, {
        body: data.body || '',
        tag: data.tag || 'pocket-home',
        icon: '/icons/icon-192.png',
        badge: '/icons/icon-192.png',
        data: { url: data.url || '/' },
      });
    })(),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = new URL((event.notification.data && event.notification.data.url) || '/', self.location.origin);
  event.waitUntil(
    (async () => {
      const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
      const open = windows[0];
      if (open) {
        await open.focus();
        open.postMessage({ type: 'open-tab', tab: url.searchParams.get('tab') });
        return;
      }
      await self.clients.openWindow(url.href);
    })(),
  );
});
