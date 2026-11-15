import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { expect, it } from 'vitest';
import { OBJECT_CLIPS } from '../src/lib/objectClips';

it('pins all six original media clips with bounded audible mono PCM and clean loop boundaries', () => {
  const evidence = JSON.parse(
    readFileSync(new URL('../../docs/issue-22/phase-4/assets.json', import.meta.url), 'utf8'),
  );
  let total = 0;
  for (const clip of OBJECT_CLIPS) {
    const bytes = readFileSync(new URL(`../public/assets/audio/${clip}.wav`, import.meta.url));
    const recipe = evidence.audio[clip.slice(7).replaceAll('-', '_')];
    expect(createHash('sha256').update(bytes).digest('hex')).toBe(recipe.sha256);
    expect(bytes.length).toBe(recipe.bytes);
    total += bytes.length;
    expect(bytes.toString('ascii', 0, 4)).toBe('RIFF');
    expect(bytes.toString('ascii', 8, 12)).toBe('WAVE');
    expect(bytes.readUInt16LE(20)).toBe(1);
    expect(bytes.readUInt16LE(22)).toBe(1);
    expect(bytes.readUInt32LE(24)).toBe(16000);
    expect(bytes.readUInt16LE(34)).toBe(16);
    let peak = 0,
      sum = 0;
    for (let n = 44; n < bytes.length; n += 2) {
      const value = bytes.readInt16LE(n) / 32768;
      peak = Math.max(peak, Math.abs(value));
      sum += value * value;
    }
    expect(peak).toBeLessThan(0.651);
    expect(Math.sqrt(sum / ((bytes.length - 44) / 2))).toBeGreaterThan(0.01);
    expect((bytes.length - 44) / 2 / 16000).toBe(recipe.seconds);
    expect(bytes.readInt16LE(44)).toBe(0);
    expect(bytes.readInt16LE(bytes.length - 2)).toBe(0);
  }
  expect(total).toBeLessThan(900000);
});
