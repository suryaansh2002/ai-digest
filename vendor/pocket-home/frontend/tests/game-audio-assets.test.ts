import { readFileSync, readdirSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { describe, expect, it } from 'vitest';
import { AUDIO_CLIPS } from '../src/lib/audioClips';
import { OBJECT_CLIPS } from '../src/lib/objectClips';
import { REVIEW_OPTIONS } from '../scripts/audio-review/options';
import {
  audioLevels,
  balanceClip,
  decodeWav,
  encodeWav,
  renderLayers,
} from '../scripts/audio-review/render';

const root = new URL('../public/assets/audio/', import.meta.url);
describe('adopted original audio', () => {
  it('ships only registered cues, with exact audition signal provenance and bounded finite PCM', () => {
    const manifest = JSON.parse(readFileSync(new URL('manifest.json', root), 'utf8')) as {
      totalBytes: number;
      clips: { id: string; sha256: string }[];
    };
    expect(
      readdirSync(root)
        .filter((file) => file.endsWith('.wav'))
        .sort(),
    ).toEqual([...AUDIO_CLIPS, ...OBJECT_CLIPS].map((id) => `${id}.wav`).sort());
    expect(manifest.totalBytes).toBeLessThan(600_000);
    for (const clip of AUDIO_CLIPS) {
      const source = REVIEW_OPTIONS.find((entry) => entry.id === clip)!;
      expect(source.source).toBe('original');
      if (!('layers' in source)) throw Error('Unreviewed audio');
      const bytes = readFileSync(new URL(`${clip}.wav`, root));
      expect(bytes.equals(encodeWav(balanceClip(renderLayers(source.layers))))).toBe(true);
      expect(manifest.clips.find((entry) => entry.id === clip)?.sha256).toBe(
        createHash('sha256').update(bytes).digest('hex'),
      );
      const levels = audioLevels(decodeWav(bytes));
      expect(levels.rms).toBeGreaterThan(0.05);
      expect(levels.peak).toBeLessThanOrEqual(0.721);
      expect(levels.seconds).toBeLessThanOrEqual(2);
    }
  });
});
