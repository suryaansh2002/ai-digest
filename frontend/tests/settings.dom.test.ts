import { describe, expect, it } from 'vitest';

describe('settings defaults', () => {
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
