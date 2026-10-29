import { describe, expect, it } from 'vitest';
import { addDays, dateInTz, dayLabel, dayNumber } from '../src/lib/date';
import { fitWithin } from '../src/lib/image';
import { PROMPTS, promptForDate, promptText } from '../src/features/quests/prompts';
import { BOTH_POSTED_BONUS, displayStreak, nextStreak, postReward } from '../src/lib/streak';

describe('dates', () => {
  it('rolls the day over at midnight in the room timezone, not UTC', () => {
    const t = new Date('2026-10-28T17:00:00Z'); // 01:00 on the 29th in Singapore
    expect(dateInTz('Asia/Singapore', t)).toBe('2026-10-29');
    expect(dateInTz('UTC', t)).toBe('2026-10-28');
    expect(dateInTz('America/Los_Angeles', t)).toBe('2026-10-28');
  });
  it('handles DST changes (a 23 or 25 hour day)', () => {
    // US spring-forward 2026-03-08, fall-back 2026-11-01
    expect(dateInTz('America/New_York', new Date('2026-03-08T04:59:00Z'))).toBe('2026-03-07');
    expect(dateInTz('America/New_York', new Date('2026-03-08T05:00:00Z'))).toBe('2026-03-08');
    expect(dateInTz('America/New_York', new Date('2026-11-01T05:30:00Z'))).toBe('2026-11-01');
    expect(dayNumber('2026-03-09') - dayNumber('2026-03-08')).toBe(1);
    expect(dayNumber('2026-11-02') - dayNumber('2026-11-01')).toBe(1);
  });
  it('adds days across month and year ends', () => {
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01');
    expect(addDays('2026-03-01', -1)).toBe('2026-02-28');
    expect(addDays('2028-03-01', -1)).toBe('2028-02-29');
  });
  it('labels days', () => {
    expect(dayLabel('2026-10-29', '2026-10-29')).toBe('Today');
    expect(dayLabel('2026-10-28', '2026-10-29')).toBe('Yesterday');
    expect(dayLabel('2026-10-20', '2026-10-29')).toMatch(/20 Oct/);
  });
});

describe('daily prompt', () => {
  it('has 30 prompts with unique keys', () => {
    expect(PROMPTS).toHaveLength(30);
    expect(new Set(PROMPTS.map((p) => p.key)).size).toBe(30);
  });
  it('is the same for the same date and changes each day', () => {
    expect(promptForDate('2026-10-29')).toEqual(promptForDate('2026-10-29'));
    expect(promptForDate('2026-10-29').key).not.toBe(promptForDate('2026-10-30').key);
  });
  it('cycles every 30 days and covers all prompts', () => {
    expect(promptForDate('2026-10-29').key).toBe(promptForDate(addDays('2026-10-29', 30)).key);
    const seen = new Set(Array.from({ length: 30 }, (_, i) => promptForDate(addDays('2026-01-01', i)).key));
    expect(seen.size).toBe(30);
  });
  it('looks up text, with a fallback for unknown keys', () => {
    expect(promptText('q01')).toBe('Your breakfast (or first snack)');
    expect(promptText('zzz')).toBe('Daily quest');
  });
});

describe('streak and rewards (mirror of the DB trigger)', () => {
  it('starts at 1, continues on consecutive days, resets after a gap', () => {
    expect(nextStreak(null, 0, '2026-10-29')).toBe(1);
    expect(nextStreak('2026-10-28', 3, '2026-10-29')).toBe(4);
    expect(nextStreak('2026-10-27', 3, '2026-10-29')).toBe(1);
  });
  it('pays 10 for a solo post, 30 when both posted, 80 on every 7th day', () => {
    expect(postReward(false, 0)).toBe(10);
    expect(postReward(true, 1)).toBe(10 + BOTH_POSTED_BONUS);
    expect(postReward(true, 6)).toBe(30);
    expect(postReward(true, 7)).toBe(80);
    expect(postReward(true, 14)).toBe(80);
  });
  it('shows a broken streak as 0 until the next both-posted day', () => {
    expect(displayStreak(5, '2026-10-29', '2026-10-29')).toBe(5); // today done
    expect(displayStreak(5, '2026-10-28', '2026-10-29')).toBe(5); // waiting on today
    expect(displayStreak(5, '2026-10-27', '2026-10-29')).toBe(0); // missed yesterday
    expect(displayStreak(0, null, '2026-10-29')).toBe(0);
  });
  it('reaches the 7-day bonus after seven consecutive both-posted days', () => {
    let last: string | null = null;
    let count = 0;
    let total = 0;
    for (let i = 0; i < 7; i++) {
      const day = addDays('2026-10-01', i);
      count = nextStreak(last, count, day);
      last = day;
      total += postReward(false, count) + postReward(true, count);
    }
    expect(count).toBe(7);
    expect(total).toBe(6 * 40 + (10 + 80)); // six ordinary days (10 + 30), then 10 + 80
  });
});

describe('image sizing', () => {
  it('shrinks the longest edge to the max and keeps the ratio', () => {
    expect(fitWithin(4000, 3000, 1600)).toEqual({ w: 1600, h: 1200 });
    expect(fitWithin(3000, 4000, 1600)).toEqual({ w: 1200, h: 1600 });
    expect(fitWithin(4000, 3000, 400)).toEqual({ w: 400, h: 300 });
  });
  it('never scales up', () => {
    expect(fitWithin(800, 600, 1600)).toEqual({ w: 800, h: 600 });
  });
  it('never returns a zero side', () => {
    expect(fitWithin(5000, 1, 1600).h).toBeGreaterThanOrEqual(1);
  });
});
