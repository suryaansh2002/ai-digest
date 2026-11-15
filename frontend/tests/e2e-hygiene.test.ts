import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const folders = ['e2e', 'art-e2e', 'audio-e2e'];
const files = (folder: string) =>
  readdirSync(folder, { withFileTypes: true })
    .filter((entry) => entry.isFile() && entry.name.endsWith('.ts'))
    .map((entry) => join(folder, entry.name));

/**
 * A fixed wait hides a race: the test passes when the machine is fast and fails when it is not. The only fixed waits
 * left are deliberate "nothing should happen" checks, where there is no event to wait for. A new one fails this test
 * until it is added here with its reason; prefer waiting for the state (see e2e/settled.ts).
 */
const FIXED_WAITS: Record<string, { count: number; why: string }> = {
  'e2e/room-controls.spec.ts': {
    count: 2,
    why: 'Edit must not resize or move the room: waits long enough for a resize to show up, then compares.',
  },
  'e2e/typing-keys.spec.ts': {
    count: 3,
    why: 'Typing in a field must not walk the avatar: holds a key for a moment and checks it did not move.',
  },
  'e2e/settings.spec.ts': {
    count: 1,
    why: 'Opening Settings must never make Rename flicker disabled: watches it for a moment.',
  },
  'e2e/arrival.spec.ts': {
    count: 2,
    why: 'No notification may be sent: waits longer than the few seconds the app waits before deciding.',
  },
  'e2e/welcome-home.spec.ts': {
    count: 1,
    why: 'Spaces the repeated request for a greeting while the pets are busy; the request itself is the action.',
  },
};

describe('browser tests wait for state, not for time', () => {
  it('has no fixed waits beyond the listed "nothing should happen" checks', () => {
    const found: Record<string, number> = {};
    for (const folder of folders)
      for (const file of files(folder)) {
        const count = (readFileSync(file, 'utf8').match(/waitForTimeout\(/g) ?? []).length;
        if (count) found[file] = count;
      }
    expect(found).toEqual(
      Object.fromEntries(Object.entries(FIXED_WAITS).map(([file, { count }]) => [file, count])),
    );
    for (const { why } of Object.values(FIXED_WAITS)) expect(why.length).toBeGreaterThan(20);
  });
});

describe('the canary journeys that run first', () => {
  const canary = JSON.parse(readFileSync('e2e/canary.json', 'utf8')) as { files: string[] };
  const specs = readdirSync('e2e').filter((name) => name.endsWith('.spec.ts'));

  it('are real spec files, listed once, and a small share of the suite so the rest still runs after them', () => {
    expect(new Set(canary.files).size).toBe(canary.files.length);
    for (const file of canary.files) expect(specs, file).toContain(file);
    expect(canary.files.length).toBeGreaterThanOrEqual(3);
    expect(canary.files.length).toBeLessThanOrEqual(Math.floor(specs.length / 2));
  });

  it('leave a non-empty rest, and every spec is in exactly one of the two sets', () => {
    const rest = specs.filter((name) => !canary.files.includes(name));
    expect(rest.length).toBeGreaterThan(0);
    expect(rest.length + canary.files.length).toBe(specs.length);
  });
});
