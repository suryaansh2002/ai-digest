/**
 * Which precached URLs the service worker may keep WITHOUT a content revision: only Vite's own hashed files,
 * flat in assets/ (assets/index-AbCdEf12.js, assets/inter-latin-wght-normal-Dx4kXJAl.woff2). Their names change
 * whenever their content does. The copied artwork and audio (assets/rooms/facings.png, assets/pets/...) keep
 * the same name when they change, so they MUST carry a revision, or a device that cached an older copy never
 * fetches the new one. (The plugin's default, "everything under assets/", got this wrong.)
 */
export const ALREADY_VERSIONED = /^assets\/[^/]+-[A-Za-z0-9_-]{8}\.[A-Za-z0-9]+$/;
