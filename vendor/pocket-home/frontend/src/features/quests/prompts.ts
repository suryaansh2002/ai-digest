import { dayNumber } from '../../lib/date';

// Easy to edit. Keep keys stable: past posts store the key, so reordering is fine but renaming isn't.
export const PROMPTS: { key: string; text: string }[] = [
  'Your breakfast (or first snack)', 'Your view right now', 'Something that made you smile today', 'Your commute or walk',
  'Something blue', 'Your desk or workspace', "What you're drinking", 'Your shoes today', 'The sky',
  "Something you're reading or watching", 'A cozy corner', 'Something green', 'Your hands doing something',
  "A snack you're craving", 'The messiest spot near you', "Something you're grateful for", 'Your lunch',
  'A shadow or reflection', 'Something old', 'Something that reminds you of us', 'Your outfit',
  'A tiny thing you noticed', "What's in your bag", 'Something yellow', "Where you're sitting",
  'Something you made', 'A sign or poster', 'Your evening', 'Something round', 'Your favourite object nearby',
].map((text, i) => ({ key: `q${String(i + 1).padStart(2, '0')}`, text }));

/** Same prompt for both people on a given date (room timezone), with no server work. */
export function promptForDate(date: string) {
  const n = PROMPTS.length;
  return PROMPTS[((dayNumber(date) % n) + n) % n];
}

export const promptText = (key: string) => PROMPTS.find((p) => p.key === key)?.text ?? 'Daily quest';
