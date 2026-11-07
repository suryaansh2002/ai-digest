import { characterLayout, characterFrames, characterSheet } from '../game/characters';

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
  const { width, height } = characterLayout(character);
  const frame = characterFrames(character, 'down').start;
  return (
    <span
      className="relative inline-flex items-end justify-center"
      style={{ width: 32 * scale, height: height * scale }}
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
          width,
          height,
          flex: 'none',
          backgroundImage: `url(${characterSheet(character, 'idle')})`,
          backgroundPosition: `-${frame * width}px 0`,
          imageRendering: 'pixelated',
          transform: `scale(${scale})`,
          transformOrigin: 'bottom center',
        }}
      />
    </span>
  );
}
