import { describe, expect, it } from 'vitest';
import {
  CHARACTERS,
  characterKeys,
  characterOrFallback,
  characterLayout,
  characterFrames,
  characterSheet,
} from '../src/game/characters';

describe('stable character catalogue and native layouts', () => {
  it('keeps the four saved legacy identities and asset paths unchanged', () => {
    const names = ['Luke', 'Max', 'Chloe', 'Ella'];
    const files = ['GuyBlonde', 'GuyBrunette', 'GirlBlonde', 'GirlBrunette'];
    characterKeys.slice(0, 4).forEach((key, i) => {
      expect(key).toBe(`char_0${i + 1}`);
      expect(CHARACTERS[key]).toMatchObject({ name: names[i], file: files[i] });
      expect(characterSheet(key, 'idle')).toBe(
        `/assets/limezu/characters/${files[i]}_idle_anim.png`,
      );
      expect(characterSheet(key, 'run')).toBe(`/assets/limezu/characters/${files[i]}_run.png`);
      expect(characterFrames(key, 'down')).toEqual({ start: 18, end: 23 });
    });
  });

  it('adds exactly four native presets with independent frame timing', () => {
    expect(characterKeys).toHaveLength(8);
    expect(characterKeys.slice(4).map((key) => CHARACTERS[key].name)).toEqual([
      'Ari',
      'Bea',
      'Kai',
      'Noor',
    ]);
    for (const key of characterKeys.slice(4)) {
      expect(characterLayout(key)).toMatchObject({ width: 32, height: 32, idleFps: 4, runFps: 8 });
      expect(
        (['right', 'up', 'left', 'down'] as const).map((dir) => characterFrames(key, dir)),
      ).toEqual([
        { start: 0, end: 3 },
        { start: 4, end: 7 },
        { start: 8, end: 11 },
        { start: 12, end: 15 },
      ]);
      expect(characterSheet(key, 'run')).toMatch(
        /^\/assets\/characters\/bumblebee\/v1\/.+-run\.png$/,
      );
    }
  });

  it.each(['', 'char_99', 'constructor', 'toString', '__proto__'])(
    'safely renders unknown key %s as Luke',
    (key) => {
      expect(characterOrFallback(key)).toBe('char_01');
      expect(characterLayout(key)).toEqual(characterLayout('char_01'));
      expect(characterSheet(key, 'idle')).toBe(characterSheet('char_01', 'idle'));
    },
  );
});
