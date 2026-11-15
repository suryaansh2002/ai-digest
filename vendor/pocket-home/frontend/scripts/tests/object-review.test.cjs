/** Offline behavioural checks for the real gallery script; no browser or speaker. */
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const { test } = require('node:test');

const page = readFileSync(join(__dirname, '../../../docs/issue-22/phase-1/index.html'), 'utf8');
const payload = JSON.parse(page.match(/type="application\/json">([\s\S]*?)<\/script>/)[1]);
const script = page.match(/<script>\s*([\s\S]*?)<\/script>/)[1];

function setup() {
  const elements = new Map();
  const events = new Map();
  const timers = new Map();
  const rafs = new Map();
  const stats = { contexts: 0, plays: 0, pauses: 0 };
  let nextId = 0;
  class Element {
    constructor() {
      this.value = '';
      this.checked = false;
      this.children = [];
      this.attrs = {};
    }
    append(...children) {
      this.children.push(...children);
    }
    add(child) {
      this.children.push(child);
    }
    replaceChildren(...children) {
      this.children = children;
    }
    setAttribute(key, value) {
      this.attrs[key] = value;
    }
    removeAttribute(key) {
      delete this[key];
    }
    focus() {}
    getContext() {
      return { clearRect() {}, drawImage() {} };
    }
  }
  const get = (id) => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };
  get('volume').value = '30';
  get('sound').checked = get('nearby').checked = true;
  const notes = ['piano_c', 'piano_e', 'piano_g'].map((note) =>
    Object.assign(new Element(), { dataset: { note } }),
  );
  const document = {
    hidden: false,
    getElementById: (id) =>
      id === 'review-data' ? { textContent: JSON.stringify(payload) } : get(id),
    createElement: () => new Element(),
    querySelectorAll: () => notes,
    addEventListener: (name, action) => events.set(name, action),
  };
  class Audio {
    constructor() {
      stats.contexts++;
    }
    pause() {
      stats.pauses++;
    }
    load() {}
    removeAttribute(key) {
      delete this[key];
    }
    async play() {
      stats.plays++;
    }
  }
  const sandbox = {
    document,
    window: { addEventListener: (name, action) => events.set(name, action) },
    Image: class {
      constructor() {
        this.complete = false;
      }
    },
    Audio,
    Option: class {
      constructor(text, value) {
        this.text = text;
        this.value = value;
      }
    },
    matchMedia: () => ({ matches: false }),
    performance: { now: () => 100 },
    setTimeout: (action) => {
      const id = ++nextId;
      timers.set(id, action);
      return id;
    },
    clearTimeout: (id) => timers.delete(id),
    requestAnimationFrame: (action) => {
      const id = ++nextId;
      rafs.set(id, action);
      return id;
    },
    cancelAnimationFrame: (id) => rafs.delete(id),
  };
  vm.createContext(sandbox);
  vm.runInContext(script + '\nglobalThis.review = {state, choose};', sandbox);
  const choose = (key) => sandbox.review.choose(payload.items.findIndex((x) => x.key === key));
  return { get, choose, notes, events, document, stats, timers, rafs, state: sandbox.review.state };
}

test('initial load is silent and has no background animation work', () => {
  const s = setup();
  assert.equal(s.stats.contexts, 0);
  assert.equal(s.stats.plays, 0);
  assert.equal(s.get('volume').value, '30');
  assert.equal(s.timers.size + s.rafs.size, 0);
  assert.equal(s.get('object').children.length, 10);
  assert.equal(s.get('character').children.length, 8);
});

test('power and media choices do not autoplay, including selection while OFF', () => {
  const s = setup();
  s.choose('record_player');
  s.get('media').value = '2';
  s.get('media').onchange();
  assert.equal(s.state.on, false);
  s.get('power').onclick();
  assert.equal(s.state.on, true);
  assert.equal(s.stats.plays, 0);
});

test('explicit listening reuses one player; changing objects stops it', async () => {
  const s = setup();
  s.choose('record_player');
  s.get('power').onclick();
  s.get('listen').onclick();
  await Promise.resolve();
  assert.equal(s.stats.plays, 1);
  s.get('listen').onclick();
  await Promise.resolve();
  assert.equal(s.stats.contexts, 1);
  assert.equal(s.stats.plays, 2);
  const before = s.stats.pauses;
  s.choose('tv');
  assert.ok(s.stats.pauses > before);
  assert.match(s.get('status').textContent, /silent/);
});

test('mute and zero volume prevent playback; unmuting never restarts it', () => {
  const s = setup();
  s.choose('record_player');
  s.get('power').onclick();
  s.get('sound').checked = false;
  s.get('sound').onchange();
  s.get('listen').onclick();
  assert.equal(s.stats.plays, 0);
  s.get('sound').checked = true;
  s.get('sound').onchange();
  assert.equal(s.stats.plays, 0);
  s.get('volume').value = '0';
  s.get('volume').oninput();
  s.get('listen').onclick();
  assert.equal(s.stats.plays, 0);
});

test('hiding the page clears timers and audio without resuming on return', () => {
  const s = setup();
  s.choose('record_player');
  s.get('power').onclick();
  s.get('listen').onclick();
  s.get('animate').onclick();
  assert.equal(s.timers.size, 1);
  s.document.hidden = true;
  s.events.get('visibilitychange')();
  assert.equal(s.timers.size + s.rafs.size, 0);
  assert.equal(s.state.animate, false);
  const plays = s.stats.plays;
  s.document.hidden = false;
  s.events.get('visibilitychange')();
  assert.equal(s.stats.plays, plays);
});

test('reduced motion does not start an animation loop', () => {
  const s = setup();
  s.get('motion').checked = true;
  s.get('motion').onchange();
  s.get('animate').onclick();
  assert.equal(s.timers.size + s.rafs.size, 0);
  assert.equal(s.state.animate, false);
});

test('piano highlights expire and a pending highlight cannot leak to another object', () => {
  const s = setup();
  s.choose('piano');
  s.notes[0].onclick();
  assert.equal(s.state.on, true);
  assert.equal(s.timers.size, 1);
  s.choose('lamp_blue');
  assert.equal(s.state.on, false);
  assert.equal(s.timers.size, 0);
});

test('all media clips are distinct audible bounded PCM candidates', () => {
  assert.equal(payload.audio.length, 7);
  assert.equal(new Set(payload.audio.map((x) => x.sha256)).size, 7);
  assert.ok(payload.audio.reduce((n, x) => n + x.bytes, 0) <= 900000);
  for (const clip of payload.audio) {
    assert.ok(clip.peak > 0.1 && clip.peak < 0.95);
    assert.ok(clip.rms > 0.02);
    const wav = Buffer.from(clip.url.split(',')[1], 'base64');
    assert.equal(wav.toString('ascii', 0, 4), 'RIFF');
    assert.equal(wav.readInt16LE(44), 0);
    assert.equal(wav.readInt16LE(wav.length - 2), 0);
  }
});

test('switching OFF cancels decorative animation work', () => {
  const s = setup();
  s.choose('record_player');
  s.get('power').onclick();
  s.get('animate').onclick();
  assert.equal(s.timers.size, 1);
  s.get('power').onclick();
  assert.equal(s.state.on, false);
  assert.equal(s.state.animate, false);
  assert.equal(s.timers.size + s.rafs.size, 0);
});

test('piano feedback expires and hiding clears an unfinished note highlight', () => {
  const s = setup();
  s.choose('piano');
  s.notes[0].onclick();
  const [id, callback] = [...s.timers][0];
  s.timers.delete(id);
  callback();
  assert.equal(s.state.on, false);
  s.notes[1].onclick();
  s.document.hidden = true;
  s.events.get('visibilitychange')();
  assert.equal(s.state.on, false);
  assert.equal(s.timers.size, 0);
});
