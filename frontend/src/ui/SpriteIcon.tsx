import { CATALOG_BY_KEY } from '../game/catalog';
import { SHEET_COLS, floorFrame, wallFrame } from '../game/themes';

const BOX = 48;

/** A catalog item's sprite cut out of the sheet with CSS (pixel-crisp), fitted into a small box. */
export function SpriteIcon({ itemKey, box = BOX }: { itemKey: string; box?: number }) {
  const def = CATALOG_BY_KEY[itemKey];
  if (def?.kind === 'egg')
    return (
      <span
        className="flex items-center justify-center text-3xl"
        style={{ width: box, height: box }}
        aria-hidden
      >
        🥚
      </span>
    );

  if (def?.kind === 'wall' || def?.kind === 'floor') {
    const frames =
      def.kind === 'wall'
        ? [wallFrame(itemKey, 0, 0, 3), wallFrame(itemKey, 0, 1, 3), wallFrame(itemKey, 0, 2, 3)]
        : [
            floorFrame(itemKey, 0, 0),
            floorFrame(itemKey, 1, 0),
            floorFrame(itemKey, 0, 1),
            floorFrame(itemKey, 1, 1),
          ];
    const cols = def.kind === 'wall' ? 1 : 2;
    const scale = def.kind === 'wall' ? 1.5 : 1.5;
    return (
      <div
        className="flex items-center justify-center"
        style={{ width: box, height: box }}
        aria-hidden
      >
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: `repeat(${cols}, 16px)`,
            transform: `scale(${scale})`,
            imageRendering: 'pixelated',
          }}
        >
          {frames.map((f, i) => (
            <div
              key={i}
              style={{
                width: 16,
                height: 16,
                backgroundImage: 'url(/assets/limezu/room_builder.png)',
                backgroundPosition: `-${(f % SHEET_COLS) * 16}px -${Math.floor(f / SHEET_COLS) * 16}px`,
                imageRendering: 'pixelated',
              }}
            />
          ))}
        </div>
      </div>
    );
  }

  const s = def?.sprite;
  if (!s) return <div style={{ width: box, height: box }} />;
  const scale = Math.min(box / s.w, box / s.h);
  return (
    <div
      className="flex items-center justify-center"
      style={{ width: box, height: box }}
      aria-hidden
    >
      <div
        style={{
          width: s.w,
          height: s.h,
          flex: 'none',
          backgroundImage: 'url(/assets/limezu/interiors.png)',
          backgroundPosition: `-${s.x}px -${s.y}px`,
          imageRendering: 'pixelated',
          transform: `scale(${scale})`,
        }}
      />
    </div>
  );
}
