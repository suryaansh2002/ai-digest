import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { beforeEach, describe, expect, it } from 'vitest';
import { CATALOG } from '../src/game/catalog';
import { SPECIES } from '../src/game/pets';
import { parseInline, parseMarkdown } from '../src/lib/markdown';
import { BOTH_POSTED_BONUS, POST_COINS, WEEK_BONUS } from '../src/lib/streak';

// ---- contrast: keep text readable (WCAG AA = 4.5:1 for normal text)
const css = readFileSync(resolve(process.cwd(), 'src/styles/index.css'), 'utf8');
const token = (name: string) => css.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`))![1];
function lum(hex: string) {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
const ratio = (a: string, b: string) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

describe('colour contrast (AA)', () => {
  const pairs: [string, string, string][] = [
    ['mist', 'dusk', 'body text on the app background'],
    ['butter', 'dusk', 'coins and headings on the app background'],
    ['ink', 'mist', 'text on panels'],
    ['mist', 'ink', 'tab bar text'],
    ['butter', 'ink', 'active tab'],
    ['ink', 'butter', 'selected chips'],
    ['ink', 'mint', 'common badge'],
    ['ink', 'sky', 'uncommon badge'],
    ['berry-strong', 'mist', 'error text on panels'],
    ['mist', 'berry-strong', 'button text'],
    ['blush', 'dusk', 'error text on the app background'],
  ];
  it.each(pairs)('%s on %s (%s)', (fg, bg) => {
    const hex = (n: string) => (n === 'white' ? '#ffffff' : token(n));
    expect(ratio(hex(fg), hex(bg))).toBeGreaterThanOrEqual(4.5);
  });
  it('buttons use white on the strong berry', () => {
    expect(ratio('#ffffff', token('berry-strong'))).toBeGreaterThanOrEqual(4.5);
  });
});

describe('markdown reader', () => {
  it('reads headings, lists, tables and inline styles', () => {
    const blocks = parseMarkdown('# Title\n\nSome **bold** and `code`.\n\n- one\n- two\n\n1. a\n2. b\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n---\n');
    expect(blocks.map((b) => b.kind)).toEqual(['heading', 'paragraph', 'list', 'list', 'table', 'rule']);
    expect(blocks[0]).toMatchObject({ kind: 'heading', level: 1, text: 'Title', id: 'title' });
    expect(blocks[2]).toMatchObject({ kind: 'list', ordered: false });
    expect(blocks[3]).toMatchObject({ kind: 'list', ordered: true });
    expect(blocks[4]).toMatchObject({ kind: 'table' });
    expect(parseInline('a **b** `c` *d*').map((p) => p.kind)).toEqual(['text', 'bold', 'text', 'code', 'text', 'italic']);
  });
  it('never produces HTML: markup in the source stays as plain text', () => {
    const [b] = parseMarkdown('<script>alert(1)</script> and <img src=x onerror=1>');
    expect(b.kind).toBe('paragraph');
    expect(JSON.stringify(b)).toContain('<script>');
    expect(JSON.stringify(b)).not.toContain('"kind":"html"');
  });
  it('drops HTML comments (the catalog markers)', () => {
    expect(parseMarkdown('<!-- CATALOG:START -->\n<!-- CATALOG:END -->')).toEqual([]);
  });
});

describe('the guide matches the code', () => {
  const guide = readFileSync(resolve(process.cwd(), '../docs/GUIDE.md'), 'utf8');
  it('lists every pet with its rarity and chance', () => {
    for (const s of SPECIES) expect(guide, s.name).toContain(`| ${s.name} | ${s.rarity} | ${s.weight}% |`);
  });
  it('states the coin rules that the code uses', () => {
    expect(guide).toContain(`| Post your first photo of the day | +${POST_COINS} |`);
    expect(guide).toContain(`+${BOTH_POSTED_BONUS} extra`);
    expect(guide).toContain(`+${WEEK_BONUS} extra`);
    expect(guide).toContain('starts with **200 coins**');
  });
  it('has an up-to-date price for every purchasable item (run `npm run catalog:sync` if this fails)', () => {
    for (const c of CATALOG.filter((c) => c.purchasable && c.kind !== 'wall' && c.kind !== 'floor')) {
      expect(guide, c.name).toMatch(new RegExp(`\\| ${c.name} \\| ${c.price} \\|`));
    }
  });
  it('covers the main topics', () => {
    for (const h of ['## Coins: how to earn and spend', '## Daily photos', '## Decorating your room', '## Pets', '## Settings', '## Quick reference: what results in what']) {
      expect(guide).toContain(h);
    }
  });
});

describe('settings defaults', () => {
  beforeEach(() => {
    localStorage.clear();
  });
  it('sound is on by default and the choice is remembered', async () => {
    const { useSettings, setSound, setMotion } = await import('../src/lib/settings');
    expect(useSettings.getState().sound).toBe(true);
    setSound(false);
    expect(JSON.parse(localStorage.getItem('pocket-home.settings')!).sound).toBe(false);
    setMotion('reduce');
    expect(document.documentElement.getAttribute('data-motion')).toBe('reduce');
    setMotion('system');
    expect(document.documentElement.hasAttribute('data-motion')).toBe(false);
    setSound(true);
  });
});

describe('offline snapshot', () => {
  it('round-trips the room state through the stores', async () => {
    const { buildSnapshot, hydrate } = await import('../src/data/offline');
    const { useSession } = await import('../src/data/session');
    const { useItems } = await import('../src/data/items');
    const { usePets } = await import('../src/data/pets');
    const { useQuests } = await import('../src/data/quests');
    const profile = { id: 'u1', display_name: 'Ada', character_key: 'char_01', accent_color: '#E8527A' };
    const room = { id: 'r1', name: 'Nook', invite_code: 'ABC123', timezone: 'UTC', wall_key: 'wall_default', floor_key: 'floor_default', coins: 42, streak_count: 2, best_streak: 2, last_streak_date: '2026-10-28' };
    useSession.setState({ status: 'ready', profile, room, members: [profile], fromSnapshot: false });
    useItems.setState({ items: [{ id: 'i1', room_id: 'r1', item_key: 'stool', is_placed: true, tile_x: 1, tile_y: 4, flipped: false }], loaded: true });
    usePets.setState({ pets: [], eggs: [], loaded: true });
    useQuests.setState({ posts: [], reactions: [], loaded: true });
    const snap = buildSnapshot()!;
    expect(snap.room.coins).toBe(42);
    // wipe, then restore
    useSession.setState({ status: 'signedOut', profile: null, room: null, members: [] });
    useItems.setState({ items: [], loaded: false });
    hydrate(JSON.parse(JSON.stringify(snap)));
    expect(useSession.getState()).toMatchObject({ status: 'ready', fromSnapshot: true });
    expect(useSession.getState().room?.coins).toBe(42);
    expect(useItems.getState().items).toHaveLength(1);
  });
  it('builds nothing when signed out', async () => {
    const { buildSnapshot } = await import('../src/data/offline');
    const { useSession } = await import('../src/data/session');
    useSession.setState({ status: 'signedOut', profile: null, room: null });
    expect(buildSnapshot()).toBeNull();
  });
});
