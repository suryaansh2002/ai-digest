import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { INTERACTION_CUES, SOUND_RECIPES, type SoundNote } from '../src/lib/soundPalette';

describe('reviewed sound recipe constraints', () => {
  it('keeps every candidate short and bounded for a shared voice-budget engine', () => {
    for (const notes of Object.values(SOUND_RECIPES) as SoundNote[][]) {
      expect(notes.length).toBeGreaterThan(0);
      expect(notes.length).toBeLessThanOrEqual(5);
      for (const note of notes) {
        expect(Number.isFinite(note.f)).toBe(true);
        expect(note.f).toBeGreaterThanOrEqual(80);
        expect(note.f).toBeLessThanOrEqual(2000);
        expect(note.t).toBeGreaterThanOrEqual(0);
        expect(note.d).toBeGreaterThan(0.01);
        expect(note.t + note.d).toBeLessThanOrEqual(0.8);
        expect(note.v ?? 0.06).toBeGreaterThan(0.0001);
        expect(note.v ?? 0.06).toBeLessThanOrEqual(0.06);
        expect(['sine', 'square', 'triangle', 'sawtooth']).toContain(note.type ?? 'square');
      }
    }
  });

  it('reserves the coin cue for a confirmed award and keeps outcome cues distinct', () => {
    const coinCues = Object.values(INTERACTION_CUES).filter((cue) => cue.recipe === 'coin');
    expect(coinCues.length).toBeGreaterThan(0);
    expect(coinCues.every((cue) => cue.timing === 'confirmed-reward')).toBe(true);
    const outcomes = ['game.win', 'game.draw', 'game.loss', 'game.complete'] as const;
    const recipes = outcomes.map((event) => INTERACTION_CUES[event].recipe);
    expect(new Set(recipes).size).toBe(outcomes.length);
    expect(recipes).not.toContain('coin');
    expect(INTERACTION_CUES['edit.preview'].timing).toBe('accepted-local');
    expect(INTERACTION_CUES['edit.rotate'].timing).toBe('confirmed-save');
    expect(INTERACTION_CUES['avatar.step']).toMatchObject({
      timing: 'actual-movement',
      priority: 'quiet',
    });
  });

  it('ships a local-file review of the actual recipes without external scripts or autoplay', () => {
    const html = readFileSync(
      new URL('../../docs/issue-3/sound-palette.html', import.meta.url),
      'utf8',
    );
    const payload = html.match(
      /<script id="sound-recipes" type="application\/json">(.*?)<\/script>/s,
    )?.[1];
    expect(JSON.parse(payload!)).toEqual(SOUND_RECIPES);
    expect(html).not.toMatch(/<(?:script|audio|iframe)[^>]+src=/i);
    expect(html).not.toMatch(/\bautoplay\s*=/i);
    expect(html).toContain("button.addEventListener('click'");
  });
});
