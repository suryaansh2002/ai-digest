import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

// ---- contrast: keep text readable (WCAG AA = 4.5:1 for normal text)
const css = readFileSync(resolve(process.cwd(), 'src/styles/index.css'), 'utf8');
const token = (name: string) => css.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`))![1];
function lum(hex: string) {
  const c = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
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
