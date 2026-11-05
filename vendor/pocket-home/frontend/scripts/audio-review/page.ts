export type ReviewClip = {
  id: string;
  name: string;
  group: string;
  use: string;
  source: string;
  seconds: number;
  peak: number;
  rms: number;
  url: string;
};

export function reviewPage(clips: ReviewClip[], previousRecipes: unknown): string {
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; media-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>Pocket Home — artwork and sound scouting</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3eadb;color:#302d3c;font:16px/1.5 system-ui,sans-serif}
main{max-width:1100px;margin:auto;padding:24px 20px 60px}h1{font-size:30px;line-height:1.2}h2{margin:28px 0 10px}
.controls{position:sticky;top:0;z-index:2;padding:14px;background:#fff9ef;border:2px solid #685768;border-radius:12px}
.row{display:flex;gap:14px;align-items:center;flex-wrap:wrap}button{font:inherit;min-height:48px;padding:10px 14px;background:#fff9ef;color:#302d3c;border:2px solid #685768;border-radius:8px;cursor:pointer}
button:hover{background:#e2d5e7}button[aria-pressed=true]{background:#d8e8d7;border-color:#396246}button:focus-visible,input:focus-visible,a:focus-visible{outline:3px solid #536ea3;outline-offset:3px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(245px,1fr));gap:10px}.cue{text-align:left}.cue small{display:block;color:#625465}
input[type=range]{width:140px}input[type=search]{width:100%;margin-top:12px;font:inherit;padding:10px;border:2px solid #685768;border-radius:8px}
img{width:100%;height:auto;border:1px solid #b2a6a1;image-rendering:pixelated}audio{max-width:100%;height:38px}#status{margin:8px 0 0;min-height:1.5em}a{color:#51417b}summary{cursor:pointer;font-weight:600}small{font-size:13px}
</style></head><body><main>
<h1>Pocket Home: more artwork and action sounds</h1>
<p>Scouting update · 4 November 2026. The starter artwork and sound direction are accepted.
Explore 11 additional furniture view sets, 17 new Kenney sound alternatives and four pat/ball-play cues below.</p>
<p>Try the <strong>speaker test</strong> first, then compare wooden knocks, soft thumps,
paper flicks, footsteps, pet voices and musical cues. These clips are balanced for this review;
footsteps would be quieter and optional in the game. New choices are awaiting your feedback.</p>
<div class="controls"><div class="row"><label for="volume">Preview level <output id="level">35%</output></label>
<input id="volume" type="range" min="0" max="100" value="35" aria-label="Preview effects volume">
<button id="stop" type="button">Stop sound</button>
<audio id="player" controls preload="none" aria-label="Selected sound player"></audio>
<a id="download" hidden download>Download selected WAV</a></div>
<p id="status" role="status">Ready — click a sound. Nothing plays automatically.</p></div>
<label for="search">Find a sound</label><input id="search" type="search" placeholder="Try pet, place, pop, wood, card…">
<p><small>One short clip at a time. No server, microphone or background loop. Close this tab to stop.
Use the device volume too if the reference tone is quiet.</small></p>
<div id="groups"></div>
<p id="empty" hidden>No matching sounds. Try a different word.</p>
<h2>Artwork coverage</h2><p>The rotation helper is shared by all placeable furniture.
Only these two existing sofas have verified alternate drawings in this starter set.
An item with one drawing keeps Flip; it will not offer Rotate until suitable art is added.
Broader furniture-facing artwork is tracked in issue #10.</p>
<img src="sofa-facing-review.png" width="1000" height="650" alt="Accepted rose and grey sofa artwork, each with four native views and 3 by 2 or 2 by 3 footprints">
<h2>More native views found</h2>
<p>New candidates: dining chairs and tables, bookcases, a hutch and writing desks.
Some support only front/rear or two orientations; they do not all have four views.
The original blue/cream sofa side strips remain unverified because they contain modular seat sections.</p>
<img src="scout-facing-review.png" width="1120" height="1230" alt="Eleven additional native-facing candidates, with original front crops, alternate drawings and source coordinates">
<p><a href="facing-coverage.csv">Full furniture coverage and remaining gaps</a> · Flip already mirrors a drawing and needs no extra artwork.
These candidates preserve existing item identities, prices and base drawings; they are not registered in the game yet.</p>
<h2>Sources and review notes</h2>
<p>New knocks, swishes, footsteps, cartoon pet voices and jingles are original procedural sound designs.
Pet voices are stylized game sounds, not wildlife recordings. Community alternatives are synthesized by
<a href="https://opengameart.org/content/birdcricketfrog-and-mosquito-sounds" target="_blank" rel="noopener noreferrer">Aj_</a>
under <a href="https://creativecommons.org/publicdomain/zero/1.0/" target="_blank" rel="noopener noreferrer">CC0</a>.
The additional menu and foley options are by
<a href="https://kenney.nl/assets/interface-sounds" target="_blank" rel="noopener noreferrer">Kenney</a>, also CC0;
original licence records and source hashes are retained. No community sound is installed in the game yet.</p>
<p>Tell me the button names you like and any that are still quiet, harsh or too similar.
Pet voices would follow deliberate taps; walking uses actual local movement. The page adds no new pet/door/game mechanics.</p>
<script id="sound-recipes" type="application/json">${JSON.stringify(previousRecipes)}</script>
<script id="review-clips" type="application/json">${JSON.stringify(clips)}</script>
<script>
'use strict';
const clips = JSON.parse(document.getElementById('review-clips').textContent);
const player = document.getElementById('player');
const volume = document.getElementById('volume');
const status = document.getElementById('status');
const download = document.getElementById('download');
const cards = [];
const groups = new Map();
let generation = 0;
let selected = null;
let activeButton = null;
player.volume = Number(volume.value) / 100;
function stop() {
  generation++;
  player.pause();
  if (Number.isFinite(player.duration)) player.currentTime = 0;
  if (activeButton) activeButton.setAttribute('aria-pressed', 'false');
}
async function play(clip, button) {
  stop();
  const own = generation;
  selected = clip;
  activeButton = button;
  download.hidden = false; download.href = clip.url; download.download = clip.id + '.wav';
  player.src = clip.url;
  player.volume = Number(volume.value) / 100;
  if (player.volume === 0) { status.textContent = 'Preview level is zero. Raise it and choose a sound.'; return; }
  status.textContent = 'Starting: ' + clip.name;
  try {
    await player.play();
    if (own !== generation) return;
    button.setAttribute('aria-pressed', 'true');
    status.textContent = 'Playing: ' + clip.name;
  } catch (error) {
    if (own !== generation) return;
    status.textContent = 'Could not play ' + clip.name + '. Try the WAV download or speaker test. ' + (error.message || '');
  }
}
player.addEventListener('ended', () => {
  if (activeButton) activeButton.setAttribute('aria-pressed', 'false');
  if (selected) status.textContent = 'Finished: ' + selected.name;
});
player.addEventListener('error', () => {
  if (activeButton) activeButton.setAttribute('aria-pressed', 'false');
  status.textContent = 'Audio could not load. Try downloading the selected WAV.';
});
for (const clip of clips) {
  if (!groups.has(clip.group)) {
    const section = document.createElement('section');
    const heading = document.createElement('h2'); heading.textContent = clip.group;
    const grid = document.createElement('div'); grid.className = 'grid';
    section.append(heading, grid);
    if (clip.group.startsWith('Previous audition')) {
      const details = document.createElement('details');
      const summary = document.createElement('summary'); summary.textContent = 'Compare the previous sounds, now level-balanced';
      details.append(summary, section); document.getElementById('groups').append(details);
      groups.set(clip.group, {section, grid, details});
    } else {
      document.getElementById('groups').append(section); groups.set(clip.group, {section, grid});
    }
  }
  const button = document.createElement('button'); button.type = 'button'; button.className = 'cue';
  button.dataset.cue = clip.id; button.setAttribute('aria-pressed', 'false'); button.textContent = clip.name;
  const note = document.createElement('small'); note.textContent = clip.use + ' · ' + clip.seconds.toFixed(2) + 's';
  button.append(note); button.addEventListener('click', () => { void play(clip, button); });
  groups.get(clip.group).grid.append(button); cards.push({button, clip});
}
volume.addEventListener('input', () => {
  document.getElementById('level').textContent = volume.value + '%';
  player.volume = Number(volume.value) / 100;
  if (player.volume === 0) { stop(); status.textContent = 'Muted.'; }
});
document.getElementById('search').addEventListener('input', (event) => {
  const query = event.target.value.trim().toLowerCase(); let visible = 0;
  for (const {button, clip} of cards) {
    button.hidden = ![clip.name, clip.group, clip.use, clip.id].join(' ').toLowerCase().includes(query);
    if (!button.hidden) visible++;
  }
  for (const group of groups.values()) {
    const any = Array.from(group.grid.children).some(button => !button.hidden);
    group.section.hidden = !any;
    if (group.details) { group.details.hidden = !any; if (query && any) group.details.open = true; }
  }
  document.getElementById('empty').hidden = visible !== 0;
});
document.getElementById('stop').addEventListener('click', () => { stop(); status.textContent = 'Stopped.'; });
document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
window.addEventListener('pagehide', stop);
</script></main></body></html>
`;
}
