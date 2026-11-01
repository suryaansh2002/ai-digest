import type { Session } from '@supabase/supabase-js';
import { makeProfile } from './room';

export function makeAuthSession(userId = makeProfile().id): Session {
  return {
    access_token: 'test-access-token',
    refresh_token: 'test-refresh-token',
    token_type: 'bearer',
    expires_in: 3600,
    user: {
      id: userId,
      aud: 'authenticated',
      app_metadata: {},
      user_metadata: {},
      created_at: '2026-10-31T00:00:00Z',
    },
  };
}
