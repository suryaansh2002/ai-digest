import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { REVIEW_OPTIONS } from '../scripts/audio-review/options';
import {
  audioLevels,
  balanceClip,
  decodeWav,
  encodeWav,
  renderLayers,
  REVIEW_SAMPLE_RATE,
} from '../scripts/audio-review/render';

function pcmFor(id: string) {
  const option = REVIEW_OPTIONS.find((item) => item.id === id)!;
  return balanceClip(
    'layers' in option
      ? renderLayers(option.layers)
      : decodeWav(readFileSync(new URL(`../art/audio-review/${option.file}`, import.meta.url))),
  );
}

describe('audible sound review regression', () => {
  it('renders every option to finite, non-silent, unclipped PCM instead of only checking recipe numbers', () => {
    expect(new Set(REVIEW_OPTIONS.map((item) => item.id)).size).toBe(REVIEW_OPTIONS.length);
    for (const option of REVIEW_OPTIONS) {
      const pcm = pcmFor(option.id);
      const { peak, rms, seconds } = audioLevels(pcm);
      expect(peak, option.id).toBeGreaterThan(0.15);
      expect(peak, option.id).toBeLessThanOrEqual(0.721);
      expect(rms, option.id).toBeGreaterThan(0.055);
      expect(rms, option.id).toBeLessThanOrEqual(0.121);
      expect(seconds, option.id).toBeGreaterThan(0.04);
      expect(seconds, option.id).toBeLessThanOrEqual(2);
      const decoded = decodeWav(encodeWav(pcm));
      expect(decoded.length).toBe(pcm.length);
      expect(audioLevels(decoded).rms, option.id).toBeCloseTo(rms, 4);
    }
  });

  it.each(['previous-place', 'previous-pop', 'previous-select', 'previous-footstep'])(
    'keeps the formerly inaudible %s audible even at the review slider level',
    (id) => {
      const { rms } = audioLevels(pcmFor(id));
      expect(rms * 0.35).toBeGreaterThan(0.02);
    },
  );

  it('uses deterministic, different waveforms for placement, pops, steps, pet voices and game outcomes', () => {
    const ids = [
      'place-wood',
      'place-cushion',
      'pop-bubble',
      'pop-pluck',
      'rotate-ratchet',
      'flip-swish',
      'step-wood',
      'step-tile',
      'step-carpet',
      'step-grass',
      'pet-dog',
      'pet-fox',
      'pet-frog',
      'pet-owl',
      'pet-squirrel',
      'pet-doe',
      'game-win',
      'game-draw',
      'game-loss',
    ];
    const hashes = ids.map((id) =>
      createHash('sha256')
        .update(encodeWav(pcmFor(id)))
        .digest('hex'),
    );
    expect(new Set(hashes).size).toBe(ids.length);
    expect(encodeWav(pcmFor('step-wood'))).toEqual(encodeWav(pcmFor('step-wood')));
  });

  it('rejects silent or corrupt media rather than making a silent success preview', () => {
    expect(() => balanceClip(new Float32Array(100))).toThrow('Silent');
    expect(() => audioLevels(Float32Array.of(NaN))).toThrow('Non-finite');
    expect(() => encodeWav(Float32Array.of(1.1))).toThrow('clipped');
    expect(() => decodeWav(Buffer.from('invalid'))).toThrow('Invalid WAV');
    expect(() => decodeWav(encodeWav(new Float32Array(100)).subarray(0, 47))).toThrow('Truncated');
    expect(() => renderLayers([])).toThrow('must contain');
    expect(() => renderLayers([{ kind: 'tone', t: 0, d: 3, f: 440 }])).toThrow('two seconds');
  });

  it('keeps pinned community sound inputs credited and intact', () => {
    const source = JSON.parse(
      readFileSync(new URL('../art/audio-review/sources.json', import.meta.url), 'utf8'),
    );
    expect(source.license).toBe('CC0-1.0');
    for (const file of source.files) {
      expect(['Aj_', 'Kenney']).toContain(file.author);
      expect(file.source_url).toMatch(/^https:\/\/opengameart\.org\//);
      expect(file.archive_sha256).toMatch(/^[a-f0-9]{64}$/);
      const input = readFileSync(new URL(`../art/audio-review/${file.file}`, import.meta.url));
      expect(createHash('sha256').update(input).digest('hex')).toBe(file.sha256);
      expect(audioLevels(decodeWav(input)).seconds).toBeLessThan(2);
    }
    expect(REVIEW_SAMPLE_RATE).toBe(24_000);
  });
});
