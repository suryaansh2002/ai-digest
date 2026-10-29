import { CHARACTERS, characterOrFallback, DIR_ORDER, FRAMES_PER_DIR } from '../game/characters';

/** A character standing still, facing the camera (first frame of the "down" row), cut from its sheet. */
export function CharacterIcon({ character, scale = 3 }: { character: string; scale?: number }) {
  const key = characterOrFallback(character);
  const frame = DIR_ORDER.indexOf('down') * FRAMES_PER_DIR;
  return (
    <span className="inline-flex items-end justify-center" style={{ width: 16 * scale, height: 32 * scale }} aria-hidden>
      <span
        style={{
          width: 16,
          height: 32,
          flex: 'none',
          backgroundImage: `url(/assets/limezu/characters/${CHARACTERS[key].file}_idle_anim.png)`,
          backgroundPosition: `-${frame * 16}px 0`,
          imageRendering: 'pixelated',
          transform: `scale(${scale})`,
          transformOrigin: 'bottom center',
        }}
      />
    </span>
  );
}
