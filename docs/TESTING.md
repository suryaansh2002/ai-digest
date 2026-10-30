# Manual two-device checklist

## Automated (Playwright)
`cd frontend && npm run e2e` runs two real Chrome contexts against your Supabase project: sign-up, pairing, presence, tap-to-walk, keyboard, partner sync, and the partner leaving. It creates throwaway `e2e-*@example.com` accounts; delete them afterwards (`delete from auth.users where email like 'e2e-%@example.com'` after deleting their rooms). Not covered: iPhone foreground recovery, resize/rotate.

## Phase 2: live room (manual)
1. Sign in as person A in one browser and person B in another (a private window works). Both should be in the same room.
2. Both see their own avatar in the room within a second. When both are online, each sees the other's avatar and the green dot in the header.
3. Click or tap a floor tile: your avatar walks there along a path. Walls are not walkable.
4. Desktop: WASD or arrow keys move freely. Keyboard cancels a tap-to-walk in progress.
5. Move on one side: the other side shows smooth movement (no jumps) with the right facing direction.
6. Close one browser tab: the other loses that avatar and the dot goes grey.
7. Resize the window or rotate the phone: the room re-fits and stays crisp.
8. iPhone: background the app for 30 seconds, then reopen. The room should recover without a manual reload (you may briefly see "Reconnecting...").
9. Settings: change your character or name; the other person sees it update live.

## Phase 3: shop and decorating (manual extras)
1. Shop tab: Furniture, Decor, Walls, Floors, Food, Eggs. A card you can't afford is disabled and says why. Eggs say "Coming soon" until Phase 5.
2. Buy something: coins drop right away on both phones. Try buying with too few coins: it refuses.
3. Room, Edit room, Inventory: tap an item, tap or drag in the room (green = OK, pink = blocked), Place item.
4. Tap a placed item: Flip, Store, or drag to move. The other phone updates within about a second.
5. Try to wall yourself in or put furniture on your partner: it refuses with a reason.
6. Walk around the new furniture: avatars pass behind tall pieces and are blocked by solid ones.
7. Both people edit at once: last write wins; if your partner moves what you're dragging, your drag cancels.

## Phase 4: quests (manual extras)
1. The Quests tab says "Share a photo from your day" (no prompt). Take photo opens the camera (or library on iPhone).
2. Portrait and landscape iPhone photos both appear upright in the feed. This is the one thing automation can't check.
3. The photo is shrunk to 1600px and under about 500 KB; thumbnails are 400px.
4. Post: coins go up (+10; a second photo the same day earns nothing and your partner gets no second toast), a "+10" floats by the coin counter, and your partner gets a toast. When both have posted: +20 more and the streak becomes 1.
5. Change your phone or a test account's date to check the day rollover (it follows the room timezone, Asia/Singapore).
6. Reactions: one per person per post; tapping again removes it. On your own photo there are no reaction buttons, only your partner's counts.
7. A person outside the room (third account) sees nothing and gets no photo links (automated in `npm run e2e`).

## Phase 5: pets (manual extras)
1. Shop, Eggs: buy a Forest egg (50 coins). Pets tab, Nursery shows a 30-minute countdown on both phones. Hatch stays disabled until it's ready.
2. When ready, tap Hatch: a reveal shows the species and a rarity badge. Your partner gets a "new pet hatched" toast.
3. In the Room tab the pet wanders, pauses, and sometimes curls up (a 💤). The two phones should show it in about the same place. Walk around: pets hop away if you place furniture on them.
4. Tap the pet in the room: its sheet opens (rename, hunger bar, feed).
5. Buy food in the Shop (Food tab), then feed from the pet sheet. Hunger drops about 4% an hour (a 🍖 appears over a hungry pet). Pets never leave or die.
6. Leave the Room tab on one phone: the other phone keeps the pets moving (it takes over the simulation after 3 seconds).
7. Rarity is server-random (weights 70 / 25 / 5). To see rare ones quickly you'd need many eggs; the database test checks the odds.

## Phase 6: polish (manual extras)
1. Settings: pick Adam, Alex, Amelia or Bob and a colour, Save profile. Your partner sees the change live (character, name, ring).
2. Sound is on by default. Buy something, place it, post a photo, hatch an egg: short beeps. Switch Sound effects off in Settings and it stays off. On iPhone, sounds start after your first tap.
3. Settings, Animations: "Reduce animations" stops the floating +coins and the hatch bounce.
4. Settings, "How Pocket Home works" opens the guide. Check a price in it against the Shop.
5. Airplane mode: open the app (installed from the home screen). It shows your last saved copy with an offline banner; buying, posting, feeding and editing are switched off. Turn airplane mode off and it recovers by itself.
6. Add `?debug=1` to the address for an FPS, connection and ping overlay. Look for a steady 60 FPS on the older iPhone while pets and both of you are moving.
7. Keyboard (desktop): Tab reaches every button and you can see the focus ring.
8. Automated: `npm run e2e` runs six specs including the offline cold start against a production build.

## Phase 7: notifications (needs the deployed app and server)
1. On each iPhone, open the installed app: Settings → Notifications → Turn notifications on → Allow. (In a Safari tab it explains you must install first.)
2. One person posts the daily photo. The other should get "<name> posted today's photo" within a few seconds. Tap it: the app opens on the Feed.
3. With the app open and visible, repeat: no system notification, just the in-app toast.
4. Before posting today, wait for the daily reminder (or run the cron job's SQL by hand). Only the person who hasn't posted gets it. After both post, no reminder.
5. Turn notifications off in Settings, post again: nothing arrives. Turn them on again: it works.
6. Stop or sleep the server, then post: the post must still succeed and earn coins.
7. Automated: `backend` pytest covers the secret checks, once-per-day logic, dead-subscription cleanup and failure handling; `npm run test:db` covers subscription privacy; `e2e/push.spec.ts` (needs `uvicorn` on :8000) checks subscribe/unsubscribe against the real project. Actual delivery to a phone can't be automated.
