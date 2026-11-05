import { tileCentre, type Tile } from './grid';

export const BALL_FLIGHT_S = 0.35;
export const BALL_BOUNCE_S = 0.18;
export type Point = { x: number; y: number };

/** Cosmetic phases only; no avatar movement or pet route is changed here. */
export function petBallPose(from: Point, tile: Tile, age: number, reduce: boolean) {
  const target = tileCentre(tile);
  const flight = reduce ? 1 : Math.min(1, age / BALL_FLIGHT_S);
  const bounce = reduce ? 1 : Math.max(0, Math.min(1, (age - BALL_FLIGHT_S) / BALL_BOUNCE_S));
  const x = from.x + (target.x - from.x) * flight;
  const groundY = from.y + (target.y + 5 - from.y) * flight;
  const lift = flight < 1 ? Math.sin(flight * Math.PI) * 14 : Math.sin(bounce * Math.PI) * 3;
  return {
    x: Math.round(x),
    y: Math.round(groundY - lift),
    groundY: Math.round(groundY),
    shadowScale: 1 - Math.min(1, lift / 14) * 0.35,
    phase: flight < 1 ? 'flight' : bounce < 1 ? 'bounce' : 'rest',
    settled: bounce === 1,
  } as const;
}
