// Reproduce only the adopted original PCM cues; no browser, server or downloaded pack.
import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { AUDIO_CLIPS } from '../src/lib/audioClips';
import { OBJECT_CLIPS } from '../src/lib/objectClips';
import { REVIEW_OPTIONS } from './audio-review/options';
import { audioLevels, balanceClip, encodeWav, renderLayers } from './audio-review/render';

const root = new URL('../public/assets/audio/', import.meta.url);
const check = process.argv.includes('--check');
if (!check) mkdirSync(root, { recursive: true });
const results = [...AUDIO_CLIPS].sort().map((id) => {
  const option = REVIEW_OPTIONS.find((entry) => entry.id === id);
  if (!option || option.source !== 'original' || !('layers' in option))
    throw new Error(`Expected reviewed original cue: ${id}`);
  const pcm = balanceClip(renderLayers(option.layers));
  const wav = encodeWav(pcm);
  const path = new URL(`${id}.wav`, root);
  if (check) {
    if (!readFileSync(path).equals(wav)) throw new Error(`Stale game audio: ${id}`);
  } else writeFileSync(path, wav);
  return {
    id,
    bytes: wav.length,
    sha256: createHash('sha256').update(wav).digest('hex'),
    ...audioLevels(pcm),
  };
});
const extra = readdirSync(root).filter(
  (name) =>
    name.endsWith('.wav') && ![...AUDIO_CLIPS, ...OBJECT_CLIPS].some((id) => name === `${id}.wav`),
);
if (extra.length) throw new Error(`Unregistered game audio: ${extra.join(', ')}`);
const total = results.reduce((sum, clip) => sum + clip.bytes, 0);
if (total > 600_000) throw new Error('Game audio exceeds its 600 KB encoded-file budget');
const manifest =
  JSON.stringify(
    {
      source: 'Original Pocket Home audition recipes',
      format: 'mono PCM16, 24000 Hz',
      totalBytes: total,
      clips: results,
    },
    null,
    2,
  ) + '\n';
if (check) {
  if (readFileSync(new URL('manifest.json', root), 'utf8') !== manifest)
    throw new Error('Stale audio manifest');
} else writeFileSync(new URL('manifest.json', root), manifest);
console.log(
  `${check ? 'Verified' : 'Generated'} ${results.length} original game clips (${total} bytes); no playback.`,
);
