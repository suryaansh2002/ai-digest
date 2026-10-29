// Row shapes we read from Supabase (mirrors supabase/migrations/0001_init.sql).
export type Profile = {
  id: string;
  display_name: string;
  character_key: string;
  accent_color: string;
};

export type Room = {
  id: string;
  name: string;
  invite_code: string;
  timezone: string;
  wall_key: string;
  floor_key: string;
  coins: number;
  streak_count: number;
  best_streak: number;
  last_streak_date: string | null;
};
