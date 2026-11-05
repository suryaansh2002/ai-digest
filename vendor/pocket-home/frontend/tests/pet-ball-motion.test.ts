import { describe, expect, it } from 'vitest';
import { BALL_BOUNCE_S, BALL_FLIGHT_S, petBallPose } from '../src/game/petBallMotion';
import { tileCentre } from '../src/game/grid';

const from = { x: 152, y: 104 };
const tile = { x: 3, y: 7 };
const centre = tileCentre(tile);

describe('pet ball feedback phases', () => {
  it('flies, bounces once and settles before a catch can consume it', () => {
    expect(petBallPose(from, tile, 0, false)).toMatchObject({
      ...from,
      settled: false,
      phase: 'flight',
    });
    const flight = petBallPose(from, tile, BALL_FLIGHT_S / 2, false);
    expect(flight.y).toBeLessThan(flight.groundY);
    expect(flight.shadowScale).toBeLessThan(1);
    const bounce = petBallPose(from, tile, BALL_FLIGHT_S + BALL_BOUNCE_S / 2, false);
    expect(bounce).toMatchObject({ x: centre.x, phase: 'bounce', settled: false });
    expect(bounce.y).toBeLessThan(centre.y + 5);
    const rest = petBallPose(from, tile, BALL_FLIGHT_S + BALL_BOUNCE_S, false);
    expect(rest).toMatchObject({
      x: centre.x,
      y: centre.y + 5,
      settled: true,
      phase: 'rest',
      shadowScale: 1,
    });
    expect(petBallPose(from, tile, 20, false)).toEqual(rest);
  });

  it('uses the same static destination throughout reduced motion', () => {
    const still = petBallPose(from, tile, 0, true);
    expect(still).toMatchObject({ x: centre.x, y: centre.y + 5, settled: true, phase: 'rest' });
    for (const age of [0.1, 0.4, 0.6, 5]) expect(petBallPose(from, tile, age, true)).toEqual(still);
  });
});
