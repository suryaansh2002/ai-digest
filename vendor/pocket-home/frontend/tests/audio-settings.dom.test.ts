import { describe, expect, it, vi } from 'vitest';

async function load(raw?: unknown) {
  vi.resetModules();
  if (raw !== undefined) localStorage.setItem('pocket-home.settings', JSON.stringify(raw));
  return import('../src/lib/settings');
}
describe('audio preference migration', () => {
  it.each([true, false])(
    'preserves the existing sound choice %s and supplies new device defaults',
    async (sound) => {
      const { useSettings } = await load({ sound, motion: 'reduce' });
      expect(useSettings.getState()).toEqual({
        sound,
        motion: 'reduce',
        effectsVolume: 0.3,
        footsteps: false,
        tellPartnerWhenHome: true,
        tellPartnerWhenSleeping: true,
      });
    },
  );
  it.each([
    [{ effectsVolume: -2, footsteps: true }, 0, true],
    [{ effectsVolume: 4 }, 1, false],
    [{ effectsVolume: '0.8', footsteps: 'true' }, 0.3, false],
    [null, 0.3, false],
    [[], 0.3, false],
  ])('sanitizes persisted values %j', async (raw, volume, footsteps) => {
    const { useSettings } = await load(raw);
    expect(useSettings.getState()).toMatchObject({ effectsVolume: volume, footsteps });
  });
  it('retains volume and footsteps while muted, clamps setters and keeps motion independent', async () => {
    const { useSettings, setSound, setEffectsVolume, setFootsteps, setMotion } = await load();
    setEffectsVolume(0.65);
    setFootsteps(true);
    setSound(false);
    setMotion('full');
    expect(JSON.parse(localStorage.getItem('pocket-home.settings')!)).toEqual({
      sound: false,
      effectsVolume: 0.65,
      footsteps: true,
      motion: 'full',
      tellPartnerWhenHome: true,
      tellPartnerWhenSleeping: true,
    });
    setEffectsVolume(NaN);
    expect(useSettings.getState().effectsVolume).toBe(0.3);
    setEffectsVolume(-1);
    expect(useSettings.getState().effectsVolume).toBe(0);
    setEffectsVolume(2);
    expect(useSettings.getState().effectsVolume).toBe(1);
  });
  it('continues with session preferences when storage is blocked or malformed', async () => {
    localStorage.setItem('pocket-home.settings', '{');
    const { useSettings, setEffectsVolume, setFootsteps } = await load();
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw Error('blocked');
    });
    expect(() => {
      setEffectsVolume(0.5);
      setFootsteps(true);
    }).not.toThrow();
    expect(useSettings.getState()).toMatchObject({ effectsVolume: 0.5, footsteps: true });
  });
});
