// Generate an offline audition page. No server, browser or speaker output.
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { SOUND_RECIPES } from '../src/lib/soundPalette';
import { REVIEW_OPTIONS } from './audio-review/options';
import {
  audioLevels,
  balanceClip,
  decodeWav,
  encodeWav,
  renderLayers,
} from './audio-review/render';
import { reviewPage, type ReviewClip } from './audio-review/page';

const inputRoot = new URL('../art/audio-review/', import.meta.url);
const sources = JSON.parse(readFileSync(new URL('sources.json', inputRoot), 'utf8')) as {
  files: { file: string; sha256: string }[];
};
const clips: ReviewClip[] = REVIEW_OPTIONS.map((option) => {
  let raw: Float32Array;
  if ('layers' in option) raw = renderLayers(option.layers);
  else {
    const file = sources.files.find((input) => input.file === option.file);
    if (!file) throw new Error(`Uncredited input ${option.file}`);
    const wav = readFileSync(new URL(option.file, inputRoot));
    if (createHash('sha256').update(wav).digest('hex') !== file.sha256)
      throw new Error(`Input changed: ${option.file}`);
    raw = decodeWav(wav);
  }
  const pcm = balanceClip(raw);
  return {
    id: option.id,
    name: option.name,
    group: option.group,
    use: option.use,
    source: option.source,
    ...audioLevels(pcm),
    url: `data:audio/wav;base64,${encodeWav(pcm).toString('base64')}`,
  };
});
const target = fileURLToPath(new URL('../../docs/issue-3/sound-palette.html', import.meta.url));
const metricsTarget = fileURLToPath(
  new URL('../../docs/issue-3/sound-scout-levels.json', import.meta.url),
);
const html = reviewPage(clips, SOUND_RECIPES);
const metrics =
  JSON.stringify(
    clips.map(({ url, ...clip }) => ({
      ...clip,
      bytes: Buffer.from(url.split(',')[1], 'base64').length,
      wavSha256: createHash('sha256')
        .update(Buffer.from(url.split(',')[1], 'base64'))
        .digest('hex'),
    })),
    null,
    2,
  ) + '\n';
if (process.argv.includes('--check')) {
  if (readFileSync(target, 'utf8') !== html || readFileSync(metricsTarget, 'utf8') !== metrics)
    throw new Error('Sound preview is stale; rebuild it');
  console.log(`Verified ${clips.length} reproducible WAV previews and measured levels`);
} else {
  writeFileSync(target, html);
  writeFileSync(metricsTarget, metrics);
  console.log(`Built ${clips.length} balanced WAV options; no playback or server started`);
}
