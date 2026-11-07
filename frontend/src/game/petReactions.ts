/**
 * How each kind of pet shows delight after a pat or a catch. Every species sheet shares one generic derived
 * "play" row, so the difference is drawn here: a small body motion per family, from existing frames and no
 * new art. Colour variants (snow fox, blue frog...) follow their base species.
 */
export type ReactionPose = {
  /** Pixels up from the ground. */
  lift: number;
  /** Pixels sideways. */
  dx: number;
  scaleX: number;
  scaleY: number;
  /** Degrees, turning about the feet. */
  angle: number;
};

export type ReactionFamily = 'dog' | 'fox' | 'squirrel' | 'frog' | 'doe' | 'owl';

const FAMILIES: ReactionFamily[] = ['dog', 'fox', 'squirrel', 'frog', 'doe', 'owl'];

/** The reaction family of a species key: `fox_snow` and `fox` are both a fox; anything unknown hops like a dog. */
export function reactionFamily(speciesKey: string): ReactionFamily {
  const base = speciesKey.split('_')[0] as ReactionFamily;
  return FAMILIES.includes(base) ? base : 'dog';
}

const hop = (t: number, height: number) => Math.sin(t * Math.PI) * height;
const REST: ReactionPose = { lift: 0, dx: 0, scaleX: 1, scaleY: 1, angle: 0 };

/** The pose at `t` (0 at the start of the reaction, 1 at its end). Every family starts and ends at rest. */
export function reactionPose(speciesKey: string, t: number): ReactionPose {
  const p = Math.max(0, Math.min(1, t));
  const fade = Math.sin(p * Math.PI); // 0 at both ends, so nothing jumps when it begins or stops
  switch (reactionFamily(speciesKey)) {
    case 'dog': // tail wag: a quick side-to-side shake with a small hop
      return { ...REST, lift: hop(p, 3), dx: Math.sin(p * Math.PI * 6) * 1.2 * fade };
    case 'fox': // pounce: crouch, then spring
      return {
        ...REST,
        lift: p < 0.25 ? 0 : hop((p - 0.25) / 0.75, 6),
        scaleY: p < 0.25 ? 1 - 0.15 * Math.sin((p / 0.25) * Math.PI) : 1 + 0.06 * fade,
      };
    case 'squirrel': // two quick hops
      return { ...REST, lift: Math.abs(Math.sin(p * Math.PI * 2)) * 4 * (p < 1 ? 1 : 0) };
    case 'frog': // one big hop, squashed on take-off and landing, stretched at the top
      return {
        ...REST,
        lift: hop(p, 8),
        scaleY: 1 + 0.12 * fade - 0.15 * Math.sin(Math.min(1, Math.min(p, 1 - p) / 0.15) * Math.PI),
      };
    case 'doe': // a gentle prance with a little sway
      return { ...REST, lift: hop(p, 4), angle: Math.sin(p * Math.PI * 2) * 3 };
    case 'owl': // flutter: lifts off the ground and shivers its wings
      return {
        ...REST,
        lift: fade * 4,
        angle: Math.sin(p * Math.PI * 8) * 6 * fade,
        dx: Math.sin(p * Math.PI * 10) * fade,
      };
  }
}
