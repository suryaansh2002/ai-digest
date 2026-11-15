import type { Dir } from './movement';
import type { Rotation } from './catalog';

export type FurnitureView = {
  facing: Dir;
  sleepLength: string | null;
  spots: { id: string; x: number; y: number }[];
  foreground: number[][];
  /** A turned bed: the lying figure is turned by this many degrees about its head so it lies along the bed. */
  angle?: 90 | 270;
};
export type FurnitureInteraction = {
  type: 'sit' | 'sleep';
  capacity: number;
  views: Partial<Record<Rotation, FurnitureView>>;
};
