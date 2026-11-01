import { CHARACTERS, characterOrFallback, DIR_ORDER, FRAMES_PER_DIR } from '../game/characters';

/** A character standing still, facing the camera (first frame of the "down" row), cut from its sheet. */
export function CharacterIcon({
  character,
  scale = 3,
  accent,
}: {
  character: string;
  scale?: number;
  accent?: string;
}) {
  const key = characterOrFallback(character);
  const frame = DIR_ORDER.indexOf('down') * FRAMES_PER_DIR;
  return (
    <span
      className="relative inline-flex items-end justify-center"
      style={{ width: 16 * scale, height: 32 * scale }}
      aria-hidden
    >
      {accent && (
        <span
          className="absolute rounded-full"
          style={{
            width: 18 * scale,
            height: 8 * scale,
            bottom: -2 * scale,
            background: accent,
            opacity: 0.55,
            border: `1px solid ${accent}`,
          }}
        />
      )}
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
