import type { SoundName } from './soundPalette';
import type { ObjectClip } from './objectClips';

/** Adopted original cues from the accepted audition; never import review tooling into the app. */
export const SOUND_CLIPS = {
  coin: 'coin-sparkle',
  buy: 'buy-register',
  place: 'place-wood',
  pop: 'pop-bubble',
  post: 'photo-post',
  hatch: 'egg-crack',
  error: 'reject-soft',
  purr: 'pat-stroke',
  toss: 'ball-throw',
  select: 'select-click',
  move: 'move-slide',
  rotate: 'rotate-ratchet',
  flip: 'flip-swish',
  store: 'store-bag',
  transition: 'room-chime',
  pet: 'pet-happy',
  feed: 'feed-crunch',
  card: 'card-paper',
  match: 'pair-match',
  mismatch: 'pair-mismatch',
  win: 'game-win',
  draw: 'game-draw',
  loss: 'game-loss',
  complete: 'game-complete',
  footstep: 'step-wood',
} as const satisfies Record<SoundName, string>;

export const PET_CLIPS = {
  dog: 'pet-dog',
  fox: 'pet-fox',
  frog: 'pet-frog',
  owl: 'pet-owl',
  squirrel: 'pet-squirrel',
  doe: 'pet-doe',
} as const;
export const STEP_CLIPS = { wood: 'step-wood', tile: 'step-tile', carpet: 'step-carpet' } as const;
export const BALL_CLIPS = { bounce: 'ball-bounce', retrieve: 'ball-catch' } as const;
export const petClip = (species: string) =>
  PET_CLIPS[species.split('_')[0] as keyof typeof PET_CLIPS];
export type AudioClip =
  | (typeof SOUND_CLIPS)[SoundName]
  | (typeof PET_CLIPS)[keyof typeof PET_CLIPS]
  | (typeof STEP_CLIPS)[keyof typeof STEP_CLIPS]
  | (typeof BALL_CLIPS)[keyof typeof BALL_CLIPS];
export const AUDIO_CLIPS: readonly AudioClip[] = [
  ...new Set([
    ...Object.values(SOUND_CLIPS),
    ...Object.values(PET_CLIPS),
    ...Object.values(STEP_CLIPS),
    ...Object.values(BALL_CLIPS),
  ]),
];

export function clipUrl(clip: AudioClip | ObjectClip): string {
  return `${import.meta.env.BASE_URL}assets/audio/${clip}.wav`;
}
