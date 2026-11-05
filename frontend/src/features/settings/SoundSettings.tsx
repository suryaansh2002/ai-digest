import { setEffectsVolume, setFootsteps, setSound, useSettings } from '../../lib/settings';
import { previewSound } from '../../lib/sound';

export function SoundSettings() {
  const { sound, effectsVolume, footsteps } = useSettings();
  return (
    <>
      <label className="flex min-h-11 items-center justify-between gap-3 text-sm">
        <span>Sound effects</span>
        <input
          type="checkbox"
          role="switch"
          checked={sound}
          className="h-6 w-6 accent-berry-strong"
          onChange={(e) => {
            setSound(e.target.checked);
            if (e.target.checked) previewSound();
          }}
        />
      </label>
      <label className="block text-sm" htmlFor="effects-volume">
        Effects volume <span aria-hidden="true">{Math.round(effectsVolume * 100)}%</span>
      </label>
      <input
        id="effects-volume"
        type="range"
        min="0"
        max="100"
        step="5"
        value={Math.round(effectsVolume * 100)}
        className="min-h-11 w-full accent-berry-strong"
        aria-valuetext={`${Math.round(effectsVolume * 100)} percent`}
        onChange={(e) => setEffectsVolume(Number(e.target.value) / 100)}
        onPointerUp={() => previewSound()}
        onKeyUp={(e) => {
          if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End'].includes(e.key))
            previewSound();
        }}
      />
      <button
        type="button"
        className="pixel-btn"
        disabled={!sound || effectsVolume === 0}
        onClick={previewSound}
      >
        Preview sound
      </button>
      <label className="flex min-h-11 items-center justify-between gap-3 text-sm">
        <span>Footsteps</span>
        <input
          type="checkbox"
          role="switch"
          checked={footsteps}
          className="h-6 w-6 accent-berry-strong"
          onChange={(e) => setFootsteps(e.target.checked)}
        />
      </label>
      <p className="text-xs">Sound settings are saved on this device. Footsteps are optional.</p>
    </>
  );
}
