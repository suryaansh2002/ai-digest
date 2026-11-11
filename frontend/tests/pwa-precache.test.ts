import { describe, expect, it } from 'vitest';
import { ALREADY_VERSIONED } from '../pwa-precache';

describe('which cached files may go without a revision', () => {
  it('accepts only Vite-hashed files that sit directly in assets/', () => {
    for (const url of [
      'assets/index-DOzjBY72.js',
      'assets/index-rA2CRBX1.css',
      'assets/createGame-Cyr8kh5l.js',
      'assets/inter-latin-wght-normal-Dx4kXJAl.woff2',
      'assets/inter-greek-ext-wght-normal-DlzME5K_.woff2',
    ])
      expect(ALREADY_VERSIONED.test(url), url).toBe(true);
  });

  it('never accepts our copied artwork and audio, which keep the same name when they change', () => {
    for (const url of [
      'assets/rooms/facings.png',
      'assets/rooms/furniture.png',
      'assets/limezu/interiors.png',
      'assets/pets/dog.png',
      'assets/characters/bumblebee/v1/preset-01.png',
      'assets/audio/pet.pat.wav',
      'assets/rooms/facings-aaaaaaaa.png', // nested: not one of Vite's flat output files
      'index.html',
      'icons/icon-192.png',
      'push-sw.js',
    ])
      expect(ALREADY_VERSIONED.test(url), url).toBe(false);
  });
});
