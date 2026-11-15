/** Package retained review captures, without opening a browser or modifying images. */
import { createHash } from 'node:crypto';
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';

const root = new URL('../../', import.meta.url);
const phase = process.argv.includes('--phase=5') ? 5 : process.argv.includes('--phase=4') ? 4 : 3;
const output = new URL(`docs/issue-22/phase-${phase}/`, root);
const report = JSON.parse(
  readFileSync(new URL('frontend/test-results/browser.json', root), 'utf8'),
);
if (report.stats.unexpected !== 0) throw new Error('Browser report contains unfinished failures');
if (phase === 3 && report.stats.expected !== 8) throw new Error('Expected eight light journeys');
if (phase >= 4) {
  const retainedPath = new URL(`frontend/test-results/issue-22-phase${phase}-preserved.json`, root);
  const retained = existsSync(retainedPath)
    ? JSON.parse(readFileSync(retainedPath, 'utf8'))
    : { passed: [] };
  type Suite = {
    file?: string;
    suites?: Suite[];
    specs?: {
      file: string;
      title: string;
      tests: { projectName: string; results: { status: string }[] }[];
    }[];
  };
  const cases = (suites: Suite[]): string[] =>
    suites.flatMap((suite) => [
      ...(suite.specs ?? []).flatMap((spec) =>
        (
          phase === 4
            ? spec.file.endsWith('object-media.spec.ts')
            : [
                'object-lifecycle.spec.ts',
                'offline.spec.ts',
                'upgrade.spec.ts',
                'room-style-offline.spec.ts',
                'furniture-rotation-offline.spec.ts',
              ].includes(spec.file.split(/[\\/]/).at(-1)!)
        )
          ? spec.tests
              .filter((t) => t.results.some((r) => r.status === 'passed'))
              .map(
                (t) =>
                  `${t.projectName}:${phase === 5 ? spec.file.split(/[\\/]/).at(-1) + ':' : ''}${spec.title}`,
              )
          : [],
      ),
      ...cases(suite.suites ?? []),
    ]);
  const current = new Set(cases(report.suites));
  const combined = new Set([
    ...current,
    ...retained.passed.map(
      (t: { engine: string; test: string; file?: string }) =>
        `${t.engine}:${phase === 5 ? t.file + ':' : ''}${t.test}`,
    ),
  ]);
  if (combined.size !== (phase === 5 ? 26 : 8) || report.stats.expected !== current.size)
    throw new Error('Expected all distinct phase journeys across current and preserved passes');
}
const names =
  phase === 5
    ? {
        ...Object.fromEntries(
          ['Luke', 'Max', 'Chloe', 'Ella', 'Ari', 'Bea', 'Kai', 'Noor'].map((name, index) => [
            `appearance-char_0${index + 1}`,
            `${name} / active media objects`,
          ]),
        ),
        'race-reconciled': 'Concurrent actions reconciled',
        'interrupted-track': 'Interrupted listening stays stopped',
        'cleanup-small-phone': 'After repeated cleanup / 320px phone',
        'offline-media-controls': 'Production v5 saved media controls',
        'offline-media-room': 'Production v5 saved room',
        'legacy-media-controls': 'Legacy v4 copy / unknown state',
      }
    : phase === 4
      ? {
          'channel-aquarium': 'Aquarium channel',
          'channel-scenery': 'Cosy scenery channel',
          'channel-programme': 'Little programme channel',
          'local-listening': 'Local listening status',
          'piano-controls': 'Local piano controls',
          'flipped-reduced': 'Native flips and reduced motion / both character families',
          'small-phone': '320px phone controls',
          'media-landscape': 'Landscape',
        }
      : {
          'all-on-phone': 'All lights ON · phone',
          'all-off-phone': 'All lights OFF · phone',
          'interact-phone': 'Accessible Interact controls',
          'seated-switch': 'Switch while seated',
          'small-phone-reduced': '320px phone · reduced motion',
          'all-on-landscape': 'Landscape',
          'offline-saved-lamp': 'Production app · cold offline copy',
        };
const manifest: Record<string, unknown> = {};
const sha = (bytes: Buffer) => createHash('sha256').update(bytes).digest('hex');
const sections = [];
for (const engine of ['chromium', 'webkit']) {
  const source = new URL(`frontend/test-results/issue-22-phase-${phase}/${engine}/`, root);
  const target = new URL(`${engine}/`, output);
  mkdirSync(target, { recursive: true });
  const captures = [];
  let cards = '';
  for (const [key, title] of Object.entries(names)) {
    const metadata = JSON.parse(readFileSync(new URL(`${key}.json`, source), 'utf8'));
    if (metadata.colors <= 20) throw new Error(`Missing rendered artwork: ${engine}/${key}`);
    const files = [];
    for (const suffix of ['page', 'room']) {
      const file = `${key}-${suffix}.png`,
        bytes = readFileSync(new URL(file, source));
      if (bytes.subarray(1, 4).toString() !== 'PNG') throw new Error(`Invalid PNG: ${file}`);
      copyFileSync(new URL(file, source), new URL(file, target));
      files.push({
        name: file,
        bytes: bytes.length,
        sha256: sha(bytes),
        width: bytes.readUInt32BE(16),
        height: bytes.readUInt32BE(20),
      });
    }
    captures.push({ key, title, ...metadata, files });
    cards += `<article><h3>${title}</h3><div class="pair"><figure><a href="${engine}/${key}-page.png"><img loading="lazy" src="${engine}/${key}-page.png" alt="${title}, ${engine} page screenshot"></a><figcaption>Page screenshot / controls</figcaption></figure><figure><a href="${engine}/${key}-room.png"><img loading="lazy" src="${engine}/${key}-room.png" alt="${title}, actual game rendering"></a><figcaption>Actual game buffer · ${metadata.colors} sampled colours</figcaption></figure></div></article>`;
  }
  manifest[engine] = captures;
  sections.push(
    `<section><h2>${engine === 'chromium' ? 'Chromium' : 'WebKit'}</h2>${cards}</section>`,
  );
}
writeFileSync(
  new URL('captures.json', output),
  JSON.stringify({ status: 'actual local browser captures', engines: manifest }, null, 2) + '\n',
);
writeFileSync(
  new URL('index.html', output),
  `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pocket Home · Phase ${phase} review</title>
<style>body{font:16px/1.5 system-ui;max-width:1100px;margin:auto;padding:24px;color:#473548;background:#f4edfa}h1{font-size:32px}article{background:white;border-radius:14px;padding:18px;margin:18px 0}.pair{display:grid;grid-template-columns:1fr 1fr;gap:20px}figure{margin:0}img{max-width:100%;max-height:700px;object-fit:contain;image-rendering:pixelated}figcaption{font-size:13px;color:#74627a}@media(max-width:620px){.pair{grid-template-columns:1fr}body{padding:14px}}</style>
<p>POCKET HOME / PHASE ${phase}</p><h1>${phase === 5 ? 'A home that handles interruptions.' : phase === 4 ? 'TV, music and piano.' : 'Lights that both partners can use.'}</h1><p>Real app captures with disposable accounts. ${phase === 5 ? 'All eight looks, real concurrent actions, interrupted listening, saved media and unknown legacy state. Measured resource counts are linked below.' : phase === 4 ? 'Three shared TV channels and music tracks, explicit local listening, piano notes, native flips and phone controls.' : 'Six lamps, fireplace, confirmed switching, seated use and read-only offline state.'} No server is needed to view this page.</p>
${phase === 4 ? `<article><h2>Review the shipped sounds</h2><p>Nothing plays automatically. Raw shipped clips start at 30% volume; the app also applies its mixer headroom. Starting one audition stops the others.</p>${['calm', 'playful', 'evening', 'piano-c', 'piano-e', 'piano-g'].map((name) => `<p>${name}</p><audio controls preload="none" src="../../../frontend/public/assets/audio/object-${name}.wav"></audio>`).join('')}</article><script>const players=[...document.querySelectorAll('audio')];players.forEach(a=>{a.volume=.3;a.addEventListener('play',()=>players.forEach(b=>{if(b!==a)b.pause()}))});document.addEventListener('visibilitychange',()=>{if(document.hidden)players.forEach(a=>a.pause())});</script>` : ''}
${phase >= 4 ? '<p>Native audio is verified in Chromium; Phase 4 PCM evidence is retained. This Windows WebKit installation lacks native Web Audio; its screenshots verify unavailable controls and visuals, not playback. Review on a physical iPhone remains open.</p>' : ''}
<p>Windows WebKit page screenshots can omit the WebGL layer. Each page is therefore paired with its actual game-buffer capture, retained separately without compositing or retouching. This is desktop browser evidence, not physical iPhone approval.</p>
<p><a href="captures.json">Capture hashes and metadata</a> · <a href="../../${phase === 5 ? 'ISSUE_22_PHASE_5_LIFECYCLE.md' : phase === 4 ? 'ISSUE_22_PHASE_4_MEDIA.md' : 'ISSUE_22_PHASE_3_LIGHTS.md'}">Implementation and test notes</a></p>${phase === 5 ? '<p><a href="validation.json">Verification summary</a> / <a href="chromium/resources.json">Chromium resource counts</a> / <a href="webkit/resources.json">WebKit resource counts</a></p>' : ''}${phase === 5 ? `<article><h2>All eight looks / actual Chromium rendering</h2><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px">${['Luke', 'Max', 'Chloe', 'Ella', 'Ari', 'Bea', 'Kai', 'Noor'].map((name, index) => `<figure><a href="chromium/appearance-char_0${index + 1}-room.png"><img style="max-height:220px" loading="lazy" src="chromium/appearance-char_0${index + 1}-room.png" alt="${name} beside active media"></a><figcaption>${name}</figcaption></figure>`).join('')}</div></article>` : ''}${sections.join('')}</html>`,
);
console.log(
  `Packaged ${Object.keys(names).length * 4} original PNGs and a local review gallery; no browser/server or image edits`,
);
