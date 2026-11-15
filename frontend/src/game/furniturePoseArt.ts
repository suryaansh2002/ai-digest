import type Phaser from 'phaser';
import art from './characterPoses.generated.json' with { type: 'json' };
import { characterOrFallback } from './characters';

export const FURNITURE_POSE_TEXTURE = 'furniture-character-poses';
export type FurniturePoseFrame = { frame: number; origin: number[]; bounds: number[] };
type Sequence = {
  hold: FurniturePoseFrame[];
  enter: FurniturePoseFrame[];
  exit: FurniturePoseFrame[];
};
export type FurniturePoseTarget = {
  item: string;
  placement: string;
  spot: string;
  label: string;
  action: 'sit' | 'sleep';
  x: number;
  y: number;
  depth: number;
  flipped: boolean;
  /** Turned beds: the lying figure is turned about its head by this angle. */
  angle?: 90 | 270;
  labelLift?: number;
};
const characters = art.characters as unknown as Record<string, { poses: Record<string, Sequence> }>;
export function characterFurniturePose(character: string, label: string) {
  return characters[characterOrFallback(character)]?.poses[label] ?? null;
}
export function loadFurniturePoseArt(scene: Pick<Phaser.Scene, 'load' | 'textures'>) {
  if (!scene.textures.exists(FURNITURE_POSE_TEXTURE))
    scene.load.spritesheet(FURNITURE_POSE_TEXTURE, art.url, { frameWidth: 48, frameHeight: 48 });
}
export function furnitureAnimationFrame(
  character: string,
  label: string,
  phase: 'enter' | 'hold' | 'exit',
  elapsed: number,
  reduced: boolean,
) {
  const sequence = characterFurniturePose(character, label);
  if (!sequence) return null;
  if (reduced) return sequence.hold[0];
  const frames = sequence[phase];
  const index =
    phase === 'hold'
      ? Math.floor(Math.max(0, elapsed) / (label.startsWith('sleep') ? 800 : 167)) % frames.length
      : Math.min(frames.length - 1, Math.floor(Math.max(0, elapsed) / 80));
  return frames[index];
}
