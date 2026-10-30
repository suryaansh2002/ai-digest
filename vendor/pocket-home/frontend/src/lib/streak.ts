import { addDays } from './date';

// Mirrors the database trigger (backend/supabase/migrations/0001_init.sql, quest_post_after).
// The DB is the source of truth; this exists to display things and to test the rules.
export const POST_COINS = 10;
export const BOTH_POSTED_BONUS = 20;
export const WEEK_BONUS = 50;
/** Photos one person can post per day (database enforces it). Only the first earns coins. */
export const DAILY_POST_LIMIT = 5;

/** Streak after both people have posted on `date`. */
export function nextStreak(lastStreakDate: string | null, streakCount: number, date: string): number {
  return lastStreakDate === addDays(date, -1) ? streakCount + 1 : 1;
}

/** Coins awarded for a post. `bothPosted` is true for the second person's post of the day. */
export function postReward(bothPosted: boolean, newStreak: number): number {
  if (!bothPosted) return POST_COINS;
  return POST_COINS + BOTH_POSTED_BONUS + (newStreak % 7 === 0 ? WEEK_BONUS : 0);
}

/** What to show: a streak that missed a day reads 0 until the next both-posted day. */
export function displayStreak(streakCount: number, lastStreakDate: string | null, today: string): number {
  if (!lastStreakDate) return 0;
  return today > addDays(lastStreakDate, 1) ? 0 : streakCount;
}
