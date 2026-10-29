import { describe, expect, it } from 'vitest';
import { env } from '../src/lib/env';

describe('env', () => {
  it('defaults the room timezone', () => {
    expect(env.roomTimezone).toBeTruthy();
  });
});
