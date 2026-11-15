/** Original synthesized fallbacks for the adopted interaction palette. */
export type SoundNote = { f: number; t: number; d: number; type?: OscillatorType; v?: number };

export const SOUND_RECIPES = {
  // Preserve the seven existing recipes exactly during this foundation phase.
  coin: [
    { f: 988, t: 0, d: 0.07 },
    { f: 1319, t: 0.07, d: 0.14 },
  ],
  buy: [
    { f: 659, t: 0, d: 0.07 },
    { f: 880, t: 0.07, d: 0.07 },
    { f: 1175, t: 0.14, d: 0.14 },
  ],
  place: [
    { f: 220, t: 0, d: 0.08, type: 'triangle' },
    { f: 165, t: 0.05, d: 0.1, type: 'triangle' },
  ],
  pop: [{ f: 520, t: 0, d: 0.06, type: 'triangle' }],
  post: [
    { f: 523, t: 0, d: 0.08 },
    { f: 659, t: 0.08, d: 0.08 },
    { f: 784, t: 0.16, d: 0.08 },
    { f: 1047, t: 0.24, d: 0.18 },
  ],
  hatch: [
    { f: 392, t: 0, d: 0.1 },
    { f: 523, t: 0.1, d: 0.1 },
    { f: 659, t: 0.2, d: 0.1 },
    { f: 784, t: 0.3, d: 0.1 },
    { f: 1047, t: 0.4, d: 0.3 },
  ],
  error: [{ f: 150, t: 0, d: 0.16, type: 'sawtooth', v: 0.05 }],
  // Preserve main's newly merged pet-action recipes.
  purr: [
    { f: 330, t: 0, d: 0.1, type: 'triangle', v: 0.06 },
    { f: 392, t: 0.1, d: 0.14, type: 'triangle', v: 0.06 },
  ],
  toss: [
    { f: 440, t: 0, d: 0.05, type: 'triangle' },
    { f: 660, t: 0.05, d: 0.08, type: 'triangle' },
  ],
  select: [{ f: 740, t: 0, d: 0.045, type: 'sine', v: 0.035 }],
  move: [
    { f: 196, t: 0, d: 0.08, type: 'triangle', v: 0.045 },
    { f: 247, t: 0.035, d: 0.07, type: 'triangle', v: 0.03 },
  ],
  rotate: [
    { f: 440, t: 0, d: 0.045, type: 'triangle', v: 0.035 },
    { f: 660, t: 0.045, d: 0.07, type: 'triangle', v: 0.035 },
  ],
  flip: [
    { f: 660, t: 0, d: 0.045, type: 'triangle', v: 0.035 },
    { f: 440, t: 0.045, d: 0.07, type: 'triangle', v: 0.035 },
  ],
  store: [
    { f: 330, t: 0, d: 0.07, type: 'triangle', v: 0.04 },
    { f: 220, t: 0.06, d: 0.09, type: 'triangle', v: 0.035 },
  ],
  transition: [
    { f: 392, t: 0, d: 0.06, type: 'sine', v: 0.03 },
    { f: 523, t: 0.05, d: 0.1, type: 'sine', v: 0.03 },
  ],
  pet: [
    { f: 587, t: 0, d: 0.08, type: 'sine', v: 0.04 },
    { f: 784, t: 0.06, d: 0.1, type: 'sine', v: 0.03 },
  ],
  feed: [
    { f: 330, t: 0, d: 0.065, type: 'triangle', v: 0.035 },
    { f: 440, t: 0.065, d: 0.065, type: 'triangle', v: 0.035 },
    { f: 523, t: 0.13, d: 0.1, type: 'sine', v: 0.035 },
  ],
  card: [{ f: 880, t: 0, d: 0.035, type: 'triangle', v: 0.025 }],
  match: [
    { f: 659, t: 0, d: 0.09, type: 'sine', v: 0.04 },
    { f: 880, t: 0.06, d: 0.13, type: 'sine', v: 0.035 },
  ],
  mismatch: [
    { f: 349, t: 0, d: 0.07, type: 'sine', v: 0.03 },
    { f: 330, t: 0.07, d: 0.09, type: 'sine', v: 0.025 },
  ],
  win: [
    { f: 523, t: 0, d: 0.09, type: 'triangle', v: 0.04 },
    { f: 659, t: 0.09, d: 0.09, type: 'triangle', v: 0.04 },
    { f: 784, t: 0.18, d: 0.18, type: 'sine', v: 0.04 },
  ],
  draw: [
    { f: 440, t: 0, d: 0.09, type: 'sine', v: 0.035 },
    { f: 440, t: 0.12, d: 0.12, type: 'sine', v: 0.03 },
  ],
  loss: [
    { f: 392, t: 0, d: 0.09, type: 'sine', v: 0.03 },
    { f: 330, t: 0.09, d: 0.13, type: 'sine', v: 0.025 },
  ],
  complete: [
    { f: 440, t: 0, d: 0.08, type: 'sine', v: 0.03 },
    { f: 523, t: 0.08, d: 0.13, type: 'sine', v: 0.03 },
  ],
  footstep: [{ f: 110, t: 0, d: 0.04, type: 'triangle', v: 0.018 }],
} satisfies Record<string, SoundNote[]>;

export type SoundName = keyof typeof SOUND_RECIPES;

type CueDefinition = {
  recipe: SoundName;
  timing:
    | 'accepted-local'
    | 'confirmed-save'
    | 'confirmed-reward'
    | 'game-transition'
    | 'rejected-action'
    | 'actual-movement';
  priority: 'quiet' | 'normal' | 'important';
};

/** Semantic cue policy. Initiating controllers own accepted actions and confirmed results. */
export const INTERACTION_CUES = {
  'edit.select': { recipe: 'select', timing: 'accepted-local', priority: 'quiet' },
  'edit.preview': { recipe: 'select', timing: 'accepted-local', priority: 'quiet' },
  'edit.place': { recipe: 'place', timing: 'confirmed-save', priority: 'normal' },
  'edit.move': { recipe: 'move', timing: 'confirmed-save', priority: 'normal' },
  'edit.rotate': { recipe: 'rotate', timing: 'confirmed-save', priority: 'normal' },
  'edit.flip': { recipe: 'flip', timing: 'confirmed-save', priority: 'normal' },
  'edit.store': { recipe: 'store', timing: 'confirmed-save', priority: 'normal' },
  'room.change': { recipe: 'transition', timing: 'accepted-local', priority: 'quiet' },
  'room.theme': { recipe: 'place', timing: 'confirmed-save', priority: 'normal' },
  'panel.change': { recipe: 'select', timing: 'accepted-local', priority: 'quiet' },
  'object.switch': { recipe: 'select', timing: 'confirmed-save', priority: 'quiet' },
  'pet.open': { recipe: 'pet', timing: 'accepted-local', priority: 'quiet' },
  'pet.pat': { recipe: 'purr', timing: 'accepted-local', priority: 'quiet' },
  'pet.throw': { recipe: 'toss', timing: 'accepted-local', priority: 'normal' },
  'pet.retrieve': { recipe: 'pet', timing: 'accepted-local', priority: 'quiet' },
  'pet.feed': { recipe: 'feed', timing: 'confirmed-save', priority: 'normal' },
  'pet.hatch': { recipe: 'hatch', timing: 'confirmed-save', priority: 'important' },
  'shop.buy': { recipe: 'buy', timing: 'confirmed-save', priority: 'normal' },
  'photo.post': { recipe: 'post', timing: 'confirmed-save', priority: 'normal' },
  'photo.save': { recipe: 'pop', timing: 'confirmed-save', priority: 'quiet' },
  'photo.react': { recipe: 'pop', timing: 'accepted-local', priority: 'quiet' },
  'nudge.send': { recipe: 'pop', timing: 'confirmed-save', priority: 'normal' },
  'game.card': { recipe: 'card', timing: 'game-transition', priority: 'quiet' },
  'game.match': { recipe: 'match', timing: 'game-transition', priority: 'normal' },
  'game.mismatch': { recipe: 'mismatch', timing: 'game-transition', priority: 'quiet' },
  'game.move': { recipe: 'pop', timing: 'confirmed-save', priority: 'quiet' },
  'game.win': { recipe: 'win', timing: 'game-transition', priority: 'important' },
  'game.draw': { recipe: 'draw', timing: 'game-transition', priority: 'normal' },
  'game.loss': { recipe: 'loss', timing: 'game-transition', priority: 'normal' },
  'game.complete': { recipe: 'complete', timing: 'game-transition', priority: 'normal' },
  'game.reward': { recipe: 'coin', timing: 'confirmed-reward', priority: 'important' },
  'action.reject': { recipe: 'error', timing: 'rejected-action', priority: 'important' },
  'avatar.step': { recipe: 'footstep', timing: 'actual-movement', priority: 'quiet' },
} satisfies Record<string, CueDefinition>;

export type InteractionCue = keyof typeof INTERACTION_CUES;
