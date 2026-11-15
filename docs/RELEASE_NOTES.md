# Release notes

## 15 November 2026: together moments, and why a piece will not turn

Four pull requests (#130, #131, #132 and #135), one database migration (0028) and one new server endpoint.

### Together moments (#23)

- **Hearts when you share a piece.** When you and your partner are both settled on the same sofa, bench or bed, little hearts float up between you, on both phones. Not while someone is still walking over. With reduced motion there is one still heart instead.
- **A little reward for cosy time.** Stay together for about 30 seconds and the house earns **+2 coins for each of you**, up to **3 times a day each** (at most 12 a day), into the shared wallet. The day follows your room's time zone. The limit is kept by the database, not by the app. Honest limit: the server can't see that you were really sitting together, so a modified app could claim it; the amount is small and capped on purpose.
- **Sleep mode.** Lying down in a bed dims your screen to a calm **Zzz**. **Tap anywhere to wake up**, or use **Stand up** or **Edit** as usual: they stay reachable. Leaving the app or going offline wakes you. Your partner just sees your character asleep in the room.
- **Goodnight.** When you go to sleep, your partner can get "**<you> went to bed.**", at most once every six hours. Switch it off under **Settings → Notifications → Tell <partner> when I go to bed** (on by default, on this device).

### Why a piece will not turn (#109)

- When you select a piece that can't turn in **Edit**, the reason now shows right under its name, not only as a tooltip: wall pieces ("hangs on the wall"), pieces that look the same from every side (plants, floor lamps, stools, round tables) and the **65 pieces that only have a front drawing so far** ("can't turn yet"). A test now makes every new Shop item either turn or say why. The missing side artwork is tracked in #133.

### Behind the scenes (#127)

- The local pre-merge check is steadier: it reports every cheap error at once, names failing tests, says when the machine slept (instead of failing), reuses unchanged backend results, runs the most failure-prone journeys first and says whether a failure happens every time or sometimes. Disposable test stacks start more reliably. A WebKit bug that made drop-down menus (TV channel, record player track) too short on iPhone is fixed.

### What was applied

- **Migration 0028** was applied to the live database on 15 November, after a read-only check and a rehearsal that rolled itself back: the house, wallet and memberships were identical before and after. It adds a locked-down table for the daily claims, one function (`claim_cosy_time`, signed-in members only) and one server-only column for the goodnight cooldown.
- **Server:** the goodnight notification needs the new `/v1/presence/asleep` endpoint, which is in the code but **has not been deployed to the server yet**. Until it is, nothing is sent when you go to bed; everything else on this page works.
- **Not done:** a check on a real iPhone: how the hearts and the sleep screen look and feel, touch targets, and a goodnight notification arriving.

## 14 November 2026: lights, TV and music you share, and finding furniture

Two pull requests (#126 and #128, with a first phase of #116), one database migration (0027) and a catalogue update. No server change.

### Lights, a TV, a record player and a piano (#22)

- **Six lamps and the fireplace can be switched on and off, and the state is shared.** Your partner sees it light up, it survives a reload, and it is saved. In the room dock, **Relax is now Interact**: it lists the objects you can switch (and still the seats and beds). You can also just tap an object in the room.
- **Three new pieces in the Shop** (all in the Living room collection): the **Walnut TV** (120 coins, three channels: Aquarium, Cosy scenery and Little programme), the **Oak record player** (90 coins, three tracks: Calm, Playful and Evening) and the **Little upright piano** (160 coins, play the notes C, E and G). The artwork and the music are original, made for Pocket Home, so there is no outside licence involved.
- **Sound only plays on a phone where you ask for it.** Switching the record player on, or choosing a track, is shared; hearing it is local: tap **Listen here**, and **Stop listening** to end it. Your partner's phone never starts music because of what you did. Music keeps playing when you close Interact so you can walk about; leaving the room, switching accounts, hiding the app or muting stops it, and it does not start again by itself. Piano notes are always just on your own phone.
- **Storing or selling an object switches it off**, and moving it to another room does too. Two people changing the same object at once is settled safely: the second change is told it was out of date instead of overwriting the first.
- **Offline,** the last confirmed state of each object is shown read only. A saved copy from an older version shows the state as unavailable instead of guessing.

### Finding furniture: search, rooms and favourites (#116, first phase)

- In the **Shop** (Furniture and Decor tabs) and in the **Edit Inventory** there is now a **name search**, **room chips** (Bedroom, Kitchen, Living room, Bathroom, Study) and **favourites**. Search and a room work together, and a line under them says how much is hidden ("Showing 9 of 88") with a **Show everything** link.
- Tap the **☆** on a piece to star it; the **★ Favourites** chip shows only your stars, with a count. **Favourites are personal**: they belong to you, on this phone, and stay after you close the app; your partner has their own and they are not shared between phones. Saved arrangements (the other half of #116) are still to come.

### Fixes

- Tapping the tile **behind or beside your partner** now walks there, as it should. After the welcome-and-wave change, only a tap on your partner's own tile offers **Wave**.

### What was applied

- **Migration 0027** (object state) was applied to the live database on 14 November, in one transaction, after a read-only check: the house, areas, coins and items were identical before and after, and no existing price changed. The six new columns and the `set_item_state` function are in place, and no object is switched on.
- **The catalogue update** was applied the same day: the three new pieces (167 pieces in all), which pieces can be switched or played, and **all eight beds can now be turned** (this was the step still outstanding from 13 November). Turning a bed is accepted by the server from now on.
- Nothing was needed on the server.
- **Not done:** a check on a real iPhone: listening and interruptions (a call, locking the screen, another app's audio), touch targets, performance, and how the Edit bar, the beds, the welcome and the filters look and feel on the device. Several of the browser checks behind these changes were run in pieces rather than as one uninterrupted pass; the PR descriptions say which.

## 13 November 2026, later: a steadier Edit mode, turning beds and a warm welcome

Three pull requests (#122, #123, #124). No database migration and no server change.

### Edit mode no longer moves the room (#107)

- Tapping **Edit** used to shrink the game area, so the whole room jumped up and covered the room name. The toolbar now **floats over the room** like the dock and takes no space from it, so the room stays exactly where it is when you start and stop editing. On a short landscape screen it becomes a strip at the right.
- **Rotate is always on the bar**, next to **Flip**, **Inventory** and **Store** (and **Place** and **Cancel** while placing), with **Done** as the one pink button. When the selected piece can't turn, Rotate is greyed out and its tooltip says why. The **Rooms** button is gone from the toolbar.
- The **room name** at the top left now stays in place and is a button: tap it to open the room list, also while editing.

### Every bed turns, and turned armchairs can be sat in (#108)

- **All eight beds** (including the Olive and Blue double beds) now **rotate to the right and left**. The head ends up on the side, and the footprint swaps for beds that are not square. They turn like the rugs do, by an exact quarter turn of the same picture, which reads as the same bed from the other way. If genuine side-view artwork turns up, it can replace these.
- You can **sleep in a turned bed**, alone or two together on a double bed, in either direction. The sleepers lie along the bed with their heads on the pillows.
- Both **cosy armchairs can be sat in when turned**, facing along the seat.

### A warm welcome, and a wave (#112)

- When you **open the app and your partner is already home** in the living room, a pet that is free (not asleep, not playing) **walks up to you and does its heart reaction**, and your partner sees it too. It happens at most once every ten minutes and only for a real arrival, not when the app reconnects. A thrown ball or a pat takes over at once, and it never touches your controls. It is separate from the "come home" notification and needs no setting.
- **Wave to your partner:** tap their character when they are in the room, then **Wave**. A 👋 shows over you for about two seconds on both phones (still, with reduced motion), the same for all eight characters. You can wave once every few seconds. It is only a gesture: nothing is saved, no notification, no coins.

### What was applied, and what is still to do

- Nothing was needed on the server or the database for these three changes.
- **The live catalogue update for the beds** (their allowed turns) was applied on 14 November, see above. Until then the server would have refused to rotate a bed.
- **Not done:** a check on a real iPhone (the Edit bar over a small phone's room, how the turned beds and the lying and sitting figures look, and how the greeting and the wave feel).

## 13 November 2026

Each room now has its own walls and floor, and you and your partner can sit and sleep on furniture together. Two pull requests (#103, #104), one database migration (0026) and no server change.

### Each room has its own walls and floor (#7)

- Every room remembers its own walls and floor. In the Shop, **try a style privately** in the room, then **Apply** it or **Cancel**; your partner only ever sees styles you have applied. Choose one of four ready-made looks, or **Copy style** from another room.
- The **Rooms** button in the dock opens saved previews of every room and shows which room your partner is in; **Go there** changes only your own view. Room changes fade in quickly (none with reduced motion).
- Saved styles work when you reopen the app offline. If you and your partner change the same room at once, the app asks you to review the saved style instead of overwriting it.
- Existing furniture, coins and room prices are unchanged. Old copies of the app keep seeing the living room's style.

### Sit and sleep together on furniture (#21)

- Tap a seat or a bed, or tap **Relax** in the dock, and your avatar walks over and sits or sleeps there, where your partner can see you. **Cancel** or **Stand up**, or tap the floor or walk, to get up.
- **Large sofas and double beds have two places**, so you can share one. It works with all eight characters in both styles.
- 26 pieces can be used (76 turn and flip views). The eight sideways armchair views could not be sat on at first; that is fixed later the same day (see below).
- No coins or rewards are involved (together-moments hearts are #23).
- The five-button dock (Rooms, Relax, Nudge, Games, Edit) fits a 320px-wide phone.

### Fix: sitting right after standing up, and the pet's ball (#21, #105)

- Tapping the sofa while you were still standing in its front tile, for example right after standing up, could do nothing and flash "Can't reach this spot". Your avatar now steps to the right spot and sits.
- When you threw a ball and stood next to where it landed, the pet could pick it up and put it down so quickly that your partner never saw it. The pet now holds the ball for at least a second.

### What was applied

- **Migration 0026** (room styles) was applied to the live database on 13 November, in one transaction, after a read-only check: the house, areas, coins, items and catalogue were identical before and after, and the living room's wooden floor carried over. The other three rooms start with the default walls and floor.
- Nothing was needed on the server, and no catalogue update.
- **Not done:** a check on a real iPhone (sit and sleep animations, safe areas, performance).

## 11 November 2026

A wooden floor, selling furniture back to the store, and rotating for dining tables and chairs, desks, shelves, cabinets, armchairs and rugs. One pull request (#91), one database migration (0023) and a catalogue update, no server change.

### A wooden floor (#88)

- **Wooden parquet** joins the free floors in the Shop's Floors tab: a warm herringbone wood. It uses artwork already in the project (an unused block of the room-tile sheet), so there is no new artwork or licence.

### Sell furniture back (#89)

- Open **Edit room → Inventory**. Each stored piece you bought has a **Sell** button showing what it pays. Tap it, check the amount, tap **Sell**: the coins go to your shared wallet and the piece disappears for both of you straight away.
- **Full price in the first week** after buying, then **1 coin less for every further full week** you have owned it, but never less than **half of what you paid**. With several copies, Sell sells the one worth the most.
- Walls, floors, food and eggs can't be sold, and a piece placed in the room has to be stored first. (The free starter furniture can be sold too, see below.) If you both sell the same piece, it is paid once. You need a connection.
- Behind the scenes each item now remembers what was paid, so a refund can never be more than you paid and a later price change does not alter it.

### Default furniture can be sold, and bought (#95)

- The four pieces every house starts with, the **Cozy bed, Little sofa, Small table and Leafy plant**, are now in the Shop (70, 60, 40 and 20 coins) and can be **sold back for their full Shop price**, from Inventory like any other piece (store it first if it is placed). They are still free and already placed in a brand-new house.
- Because they cost nothing to start with, selling all four is a one-time 190 coins. Changing that is one line in the server's `sell_item` if you want a different rule.

### Your partner hears when you come home (#98)

- When you open the app and your partner is **not** there, they get a notification: "Suryaansh is in the Living room. Come and say hi." The room name is the one you are in.
- **At most once an hour per person**, however often you open and close the app, and none if your partner is already in the house. The app waits a few seconds after opening to be sure they haven't just arrived too.
- It is kept in the Notification history like the other notifications.
- **Turn it off** in Settings → Notifications → "Tell my partner when I come home" (on by default, per device).
- The server decides who is told, what it says and whether the hour has passed (the cooldown is claimed atomically, so two phones can't both send); the hour can be changed with the server setting `POCKET_ARRIVAL_COOLDOWN_MINUTES`.

### More furniture you can rotate (#90, first part)

- Until now only the two cosy sofas could turn. Now **Rotate** also works on the **oak and cream dining chairs** (all four directions), the **oak and rustic dining tables** (a second orientation, so a wide table can stand the other way), and the **three oak bookshelves, the cream display cabinet, the cookbook hutch and the two writing desks** (front and back).
- These are real drawings from the same free pack the sofas came from, so they look right. A turn must still fit around furniture and walking paths, as before.
- **Rugs and armchairs turn too.** Every **rug and bath mat** (for example the Blue and gold rug) turns to its other orientation, and the **cream and grey cosy armchairs** turn to face right or left. These use the same picture turned a quarter turn, which is exact for flat rugs and looks right for the armchairs drawn from above. It is a deliberate exception to using only real drawings, recorded in `docs/ASSETS.md`.
- **Still not rotatable:** beds, the other sofas and everything drawn straight on, because turning those looks wrong and no real drawings of them have been found yet (tracked in #10). #90 stays open for those.

### Fix: new artwork now reaches phones that already had the app (#93)

- **What went wrong:** right after the rotation release, rotating the cream cosy armchair drew chopped pieces of a sofa, the blue and gold rug disappeared when rotated, and the sofas broke too. Nothing was lost; the saved furniture was fine. The app on the phone kept using the old, shorter artwork sheet it had saved earlier, while the new code looked for the new pieces in a taller one.
- **Why:** the saved-copy cache treated everything in the app's `assets` folder as "never changes", so an updated picture or sound was never downloaded again by a device that already had it. This applied to all the copied artwork and audio, not only furniture.
- **Fix:** only the app's own generated files are treated as unchanging now; pictures and sounds are re-downloaded when they change. Tests check this in the built app.
- **What you do:** open the app and accept the update banner when it appears. If rotating still looks wrong, clear the site data for the app once (or remove and re-add it to your home screen) and reopen it.

### Deployment notes

1. **Frontend:** deployed by Vercel from main.
2. **Database, applied on 11 November 2026:**
   - `backend/supabase/migrations/0023_sell_back.sql` was applied to the hosted database by hand. Before and after, the items fingerprint (10 items) and the shared coins (62) were identical. Six bought items now carry their catalogue price as price paid and the four free starter pieces carry 0. `buy_item` records the price, `sell_item` and the refund function exist, and items now send full rows on delete.
   - `backend/supabase/seed_catalog.sql` was then run: 164 catalogue rows (the wooden floor added) and 29 pieces that may rotate (the two cosy sofas, the 11 real-view pieces, the two armchairs and the 14 rugs and mats).
   - The frontend deployed from main when #91 merged, so selling, the wooden floor and the new turns work together.
3. **No server update.**
4. **Default furniture (#95), applied on 11 November 2026:** `backend/supabase/migrations/0024_sell_starter_pieces.sql` and then `backend/supabase/seed_catalog.sql` were applied to the hosted database by hand. Before and after, the items fingerprint (10 items, including price paid) and the shared coins (62) were identical. The four starter pieces now have Shop prices (bed 70, sofa 60, table 40, plant 20) and are purchasable, the catalogue has 164 rows and 29 rotatable pieces, and `sell_item` pays a free starter piece its full Shop price.
5. **Arrival notifications (#98), applied on 11 November 2026:** `backend/supabase/migrations/0025_arrival_notifications.sql` was applied to the hosted database by hand (it adds one empty column; the memberships, items and the 62 shared coins were identical before and after). The updated server was pulled into the `ai-digest` repo (its 97 tests pass with the vendored copy) and pushed to `main`, which also carried seven pending trading-lab commits already on that repo. Render rebuilt it: `POST /pocket/v1/presence/arrived` now answers 401 without a sign-in (it was 404 before), and the browser pre-check is allowed from both web addresses. Nothing was sent during these checks.

### Known limits and follow-ups

- **Not tried on a real iPhone,** only in browser engines.
- **Existing furniture:** everything bought before this update is treated as bought at today's catalogue price, so older pieces already have a little depreciation. The free starter pieces are recognised by being created with the house.

| PR | Title | Closes |
|---|---|---|
| #91 | A wooden floor, selling furniture back and more rotatable furniture | #88, #89, part of #90 |

---

## 7 November 2026

Pets now bring the ball back, each kind of pet shows delight in its own way, you can look back at every nudge and notification, and the in-app guide is brought up to date. Two pull requests (#82 and #86). #86 adds one database migration (0022) and a server update, which are not live until applied (see Deployment notes).

### Pets bring the ball back (#61, first part)

- Throw a ball and your pet still chases and catches it. It now **carries the ball back** above its head, walks to where you are standing and puts it down. The ball shows for a moment and goes. Your partner sees the return too.
- If you move, the pet follows you. If your tile is blocked it stops on a free tile beside you.
- If you have left the room, the pet can't reach you, or it takes more than about 10 seconds, it simply puts the ball down. Your controls are never locked.

### Each pet reacts in its own way (#61)

- After a pat or a catch: dogs wag, foxes pounce, squirrels hop twice, frogs take one big hop, does prance and owls flutter. Colour variants match their kind. With reduced motion on, the pets stay still and only the hearts show, as before.
- These are drawn with small movements from the existing pet art; no new artwork. Real wag or wing frames, and genuine pat and throw poses for the characters, are tracked in #81.

### Notification history (#85)

- **Settings → Notifications → Notification history** lists every nudge and notification you sent or received, newest first, grouped by day (Today, Yesterday, then dates). Each entry shows the time, what it said, and who it was from or to.
- Things you sent say how it went: delivered to their phone, or that your partner has notifications off or it couldn't be delivered. Either way they can read it in their own history. **Show older** goes further back.
- It covers nudges, "your partner posted", hungry pets, little surprises, game turns and the daily reminder. Messages sent before this update are not in it, and only the two of you can read it. It needs a connection to load.

### The guide is up to date (#84)

- "How Pocket Home works" now covers card tables, patting and playing with pets, game-turn notifications, Settings and the new history, with a matching entry in the quick reference and the questions.

### Deployment notes

1. **Pets (#82), frontend only:** deployed by Vercel from main. Older apps ignore the new "carrying" hint, so a mixed pair of phones still works.
2. **History (#86), applied on 7 November 2026:**
   - **Database:** migration `0022_notification_history.sql` was applied to the hosted database by hand (the table did not exist beforehand; afterwards it has row-level security on, one read policy, read-only access for signed-in users, none for anonymous, and no rows). No existing table or data was touched.
   - **Server:** the updated server was pulled into the `ai-digest` repo (its 97 tests pass with the vendored copy) and pushed to its `main`, so Render rebuilds it. Render keeps the old version serving while it builds, so the health check cannot show which version is live.
   - **Not yet confirmed:** that the new server is live and records a message. The first nudge sent after the rebuild is the real test; it should appear in both people's Notification history.
   - Until the new server is live, nothing new is recorded and the screen simply shows "Nothing here yet". Sending nudges and notifications never depends on the history.

### Known limits and follow-ups

- **Phone check is still yours:** the return and the reactions were checked in Chrome and Safari engines only, not on a real iPhone, and nobody has judged by eye how the reactions look on a device.
- **The ball is drawn above the head for every pet.** Per-species mouth positions were not measured.
- **One earlier gate failure, not reproduced:** the throw journey failed once on Chromium before a final change (a neighbouring-tile fallback and a recorded reason for how each carry ended). The later full gate passed.
- **#61 stays open** for the character poses and new art (#81).
- **History checks:** #86 was merged on lighter checks than the usual full gate, at your request: lint, types, format, 945 frontend tests, 205 server tests and the database suites (including a new policy test for the history table). The browser journeys were not run for it.

| PR | Title | Closes |
|---|---|---|
| #82 | Pets carry the ball back, with species reactions | #61 (part) |
| #86 | Notification history and a refreshed guide | #84, #85 |

---

## 6 November 2026

Four new characters, tappable card tables, a fix for Rename in Settings, a clearer "sending" state for nudges, and two fixes for things you noticed: the W, A, S and D keys, and the daily reminder's time. Six pull requests (#67, #69, #72, #74, #76 and #79) plus a research pull request (#68), no database migration, one server update.

### Four new characters (#6)

- **Ari, Bea, Kai and Noor** join Luke, Max, Chloe and Ella, so there are now **eight free looks** to choose from in Settings. Everyone keeps the look they already had.
- The picker is bigger and easier to tap: two columns on a phone, four on a wide screen, and the whole card is the button. Your choice is only saved when you press **Save profile**, and a failed save keeps your pick on screen so you can try again.
- The new characters are slightly larger than the originals (32 by 32 pixels instead of 16 by 32) and walk and idle with their own four-frame animations. Names sit a little higher above their heads so they stay readable.
- The artwork is by Ordinary Bumblebee (CC0). It is credited in Settings and is cached for offline use. If a character's pictures ever fail to load, the game shows the first character instead and keeps your saved choice.
- **Not included:** a character editor with sliders and outfits. The research for it is in #5 (merged as #68; no change to the app) and the editor itself is #13.

### Rename in Settings no longer sometimes does nothing (#66)

- **The problem:** in Safari especially, tapping **Rename** sometimes did nothing. The cause was not the form itself: opening Settings tore down and rebuilt the app's live connection, which reloaded the house, and for a moment the Rename button was switched off. A tap in that moment was lost.
- **The fix:** the live connection now stays connected when Settings opens and closes, so the button is never switched off by it. As a bonus your partner no longer sees you flicker offline each time you open Settings.
- It failed about 2 times in 10 before; the same test passed 20 times in a row in Safari afterwards.

### Card tables open Mini-games (#24, first half)

- Tap a dining table (Oak, Rustic or Round cream) in your room and the Mini-games sheet opens, the same one as the dock's Games button. Taps on the table's floor footprint count; tapping elsewhere works as before.
- No new item, price or database change: houses that already own one of these tables get it on the next app load. Cats and dogs napping on the table (the other half of #24) wait on #21, so #24 stays open.

### Nudges show that they are sending (#73)

- A nudge goes through the server and can take a few seconds. The one you tapped now turns into a solid **Sending…** button with a small spinner, the others are dimmed, and a line at the top says "Sending to <partner>…" (screen readers announce it too).
- When it arrives the sheet closes with the usual "Sent to <partner>" message. If it fails, the sheet stays open, the button goes back to normal and you are told to try again. With reduced motion on, the spinner does not turn but the words remain.

### W, A, S and D work in text fields again (#64)

- **The problem:** while the room screen was showing, the game claimed W, A, S, D and the arrow keys for the whole page, so those letters never arrived in a text field, and they also walked your character while you typed.
- **The fix:** the game now reads those keys without blocking them, and ignores them whenever a text field, slider or menu has the keyboard. Walking with the keyboard works as before.
- **Honest limit:** the cause was found and proven, but the photo caption itself could not be made to lose letters in desktop Chrome or Safari after visiting the room. Please try a caption with W, A, S, D on your phone; the pet rename box opened from the room was definitely affected.

### The daily reminder is at 11pm (#65)

- The reminder now goes out at **11pm in your house's own time zone** (it was 7pm Singapore time), only to whoever has not posted that day. If you both have, nothing is sent.
- The job checks every 15 minutes but acts only during that hour, so a slow wake-up of the server can't skip the day, and the existing once-a-day limit stops duplicates. It follows daylight saving, and the hour is a setting (`POCKET_REMINDER_HOUR`).
- The notification now says "Take a photo before the day ends and keep your streak going."
- It replaces the 7pm reminder rather than adding a second one.

### Deployment notes

1. **Frontend:** deployed by Vercel from main.
2. **Server:** the vendored server in the `ai-digest` repo was updated and pushed (186 server tests pass on the vendored copy).
3. **Reminder schedule:** the database job was switched from once a day (11:00 UTC) to every 15 minutes at 01:05 Singapore time on 6 November, after a rehearsal that was rolled back. The first run after it (01:15) succeeded and did nothing, as it should outside 11pm, which also showed the new server was live. The first real reminder went out at 11pm on 6 November (23:00:06), one person was reminded, and the once-a-day limit held on the later checks.

### Known limits and follow-ups

- **Phone checks are still yours:** the new characters, the Rename fix and the sending state have been checked in Chrome and Safari engines only, not on a real iPhone.
- **Test runs:** the local gate sometimes fails to start a test database because of a port clash in the test runner; re-running clears it.
- **One flaky pet test (fixed on 7 November, #75):** the test "the pet host keeps the living-room simulation running…" sometimes timed out, in both browser engines. The app was fine: the test judged "still running" by a pet's position or timer, and a pet that curls up for a nap stays put with a fresh 8 to 16 second timer. It now reads a small debug-only clock of how long the host has run the simulation. I could not make the old version fail on demand, so the diagnosis comes from the code and a forced-nap check, not a reproduction.

| PR | Title | Closes |
|---|---|---|
| #67 | Stop the room's walking keys blocking W, A, S and D in text fields | #64 |
| #69 | Send the daily photo reminder at 11pm in the house's own time zone | #65 |
| #68 | Wardrobe and character-art research (by aish21; no app change) | #5 |
| #72 | Four free character options (by aish21) | #6 |
| #74 | Keep the live connection mounted when Settings opens | #66 |
| #76 | Show a clear sending state while a nudge goes | #73 |
| #78 | Make the pet host simulation test read the simulation clock | #75 |
| #79 | Tapping a card table opens Mini-games | #24 (first half) |

---

## 5 November 2026

You can now turn the two cosy sofas, and the app has a proper sound system with a volume control. It is one big pull request (#58, by aish21), a pet fix from aish21 later the same day (#62), a small change before it (#57), one database migration (0021) and a change to how this project is tested. No server update was needed.

### Turn your furniture (#3)

- **Rotate** appears in the edit controls for furniture that has more than one prepared view. Today that is the **rose cosy sofa** and the **grey cosy sofa**, which have four views each. Everything else keeps Flip and Store.
- Each view is real artwork drawn for that direction, not a rotated picture. Turning keeps the same top-left floor tile, is **free**, and keeps Flip. A turn has to fit around furniture, people and walking space, using the same footprint for drawing, collisions and walking.
- Stored furniture remembers its direction and flip. You can turn an item while placing it from your inventory: **Place item** saves the whole pose and **Cancel** keeps the saved one.
- Your partner sees turns live. If you both change the same piece at the same moment, the later save is refused and the piece shows the winner's version instead of overwriting it. A save that is not confirmed is checked against the server and never repeated.
- Rotation works offline only for looking; turning needs a connection. Saved rooms keep their directions for offline viewing.
- Existing prices, starter items and house limits are unchanged.

**Switched on for your house.** Rotation ships off by default and is enabled per house. Your house, **Our Nook**, now has it on.

### Sound you can control (#58)

- **35 short original sounds** for furniture actions, buying, pets, photos, nudges, games and walking. They are made for this app (none are from a sound pack), and they are in the app so they work offline.
- **Settings → Sound** has the on/off switch, an **Effects volume** (30% to start, with a **Preview sound** button) and a **Footsteps** switch (off by default). Your choices are remembered on each device.
- Sounds belong to what you just did: a confirmed action or result plays its sound, but a balance refresh, your partner's moves and your partner earning coins stay quiet. Sound stops when the app goes to the background and wakes up on your next tap.
- Everything still works if a sound fails to load or the browser has no audio.

### Pet Play no longer gets stuck (#60)

- **The bug:** choosing **Play** and then switching rooms left a throw armed, so your next tap on the floor made an invisible ball instead of walking your character.
- **The fix:** Play is tied to the room it started in. Switching rooms, entering Edit or opening a pet's details cancels it, and your next tap walks normally. Pets keep their living-room routine while you visit another room, and your partner's pats and throws still arrive.
- A ball your pet can't reach is refused with a message. Floating hearts now clean up reliably, and a moving pet keeps its pat reaction.
- **Small touches:** a little ball appears beside your character while Play is ready, a thrown ball arcs and bounces, a catch gets a sparkle, a patted pet turns to face you and nods, and a successful feed shows the food and a happy hop. All of it has a still alternative with reduced motion, and the ball is drawn by the app (no new artwork).
- **Not claimed:** the original report of the app freezing on an iPhone could not be reproduced, so this is not described as fixed. The reproduced input bug is.

### How the project is tested now (#57)

GitHub's free build minutes for the private repository ran out on 3 November, and going over costs money, so **hosted CI is switched off**. `scripts/pre-pr.sh` now runs every test suite on your own computer (unit, database, integration and the Chromium and WebKit browsers) and must pass before a PR is opened. aish21's PR extended it to Windows and added the audio checks.

### Deployment notes

1. **Database:** migration 0021 and the sofa rotation allow-list were applied to the live database before the PR was merged, after a rehearsal that was rolled back. Direct edits to furniture rows are now blocked; furniture moves through one checked function. Existing prices, starters and items were untouched (5 items, 163 catalogue rows).
2. **Merge:** #58 was merged to main after its fixes (below). The frontend deployed from main on Vercel with no hosted checks.
3. **House switch:** rotation was then enabled for the house, which also makes the database require the new furniture-saving path.
4. **Server:** no change, so no server deploy.

**Before merging, review found and fixed two bugs.** Placing a stored item failed on a database that had not had migration 0021 yet, and one furniture item that an older app version did not know made the whole furniture list fail to load; both are fixed and tested. The test runner also failed its own lint.

### Known limits and follow-ups

- **Update both phones.** Once rotation is on, an older, not-yet-reloaded copy of the app cannot move furniture until it updates, and may draw a turned sofa wrongly. Reload the app on each phone. Rotation can be paused later, but the new saving path stays required and saved directions are kept.
- **Not checked on a real device:** touch use on an iPhone, speaker and headphone balance, the silent switch and phone-call interruptions. The WebKit test browser on Windows has no Web Audio, so four sound-playback checks were skipped there; they were run on a Mac instead.
- **Furniture:** only the two cosy sofas turn so far. More pieces need more prepared views.
- **Two small sound quirks:** the first sound after opening the app can be skipped if your first tap is a bottom-tab button, and un-reacting to a photo still plays the reaction sound.

| PR | Title | Closes |
|---|---|---|
| #57 | Switch off hosted CI and run every suite locally | |
| #58 | Furniture rotation and scoped gameplay audio | #3 |
| #62 | Pet Play fixes and animation polish (by aish21) | #60 |

---

## 4 November 2026

A smaller follow-up to yesterday's release: you can now pat and play with your pets, save feed photos to your phone, and the economy has been checked against the whole furniture catalogue. It is four pull requests and one database migration (0020). No server update was needed.

### Pats and play with your pets (#11)

Pets are now something you can touch, not just watch. Nothing here is a chore: no coins, no hunger effect and no penalty for not playing.

- **Tap a pet to pat it.** It hops, hearts float up and there is a soft purr. Your partner sees the same reaction live.
- **A small action bar** shows the pet's name, **Play** and **Details**. It tidies itself away after 8 seconds or when you tap the floor. **Details** opens the existing pet sheet, which is also still reachable from the Pets tab. This changes what a tap on a pet does: it used to open the sheet directly.
- **Play:** tap Play, then tap the floor. A ball lands there and the pet runs to it, on both phones. Cancel changes your mind.
- **Feeling loved:** a pat or game puts a heart above the pet, and a "Feeling loved" line in its sheet, for two hours.
- Sound follows the sound setting. With reduced motion on, the pet does not hop and the hearts simply appear.
- Offline, a pat works on your own phone. Your partner sees it, and the heart is remembered, only when you are connected.

**Database:** migration 0020 adds `pets.last_petted_at` and the `pet_interact` function. It is members-only, allows one write per pet every 10 seconds, never changes fullness or coins, and clients cannot write the column directly. It was applied to the live database before the code was merged, after a rehearsal that was rolled back.

### Sleeping and playing pets (#16)

Pets now look like they are sleeping and playing, not just standing still.

- **Sleep:** a curled-up, slowly breathing pose on its side, facing left or right. It replaces the faded standing sprite.
- **Play:** a bounce after a pat or a caught ball, on both phones. A pet that feels loved (💗) also starts small games of its own while it wanders.
- All 12 kinds of pet can do both, colour variants included. With reduced motion on, they hold a still pose instead.
- The new frames are derived from the existing artwork (squashed and mirrored), so there is no new artwork to credit. The original animations are unchanged.

### Save photos to your phone (#53)

The photo gallery has a new **Save** button that saves the full-size photo.

- **On a phone** it opens the share sheet with the photo as a file. Choose **Save Image** to put it in Photos.
- **On a computer, or a browser that can't share files,** it downloads a file named like `pocket-home-2026-11-03-ada.jpg` (the day and who took it).
- It works for your own photos and your partner's, and shows only what the post-first rule already lets you see.
- You get a "Photo saved" toast after a download and a clear message if it fails. Closing the share sheet is not treated as an error. It needs a connection and is disabled offline.

### The economy, checked against the real catalogue (#14)

No prices or coin amounts changed. All 146 placeable items were checked against the income model: the average price is 56.5 coins (the model assumes 57) and a realistic room comes to about 680 coins, as modelled.

- **Owning the whole catalogue** costs 8,255 coins, about 93 days for a devoted couple, 177 for a typical one and 332 for a casual one. `npm run economy` prints it.
- **New tests** keep the mini-game reward (5 per round, 20 a day) in step with migration 0013, and guard the pace of owning the catalogue and the model's price assumption.
- `docs/ECONOMY.md` and `PROJECT_SPEC.md` carry the real numbers.

### Deployment notes

1. **Database:** migration 0020 was applied first.
2. **Merges:** #51, #52, #54 and #56 were merged to main. The frontend deploys from main on Vercel.
3. **Server:** no change, so no server deploy.

### Known limits and follow-ups

- **Saving photos on iPhone:** the share-sheet path (Safari's share sheet and "Save Image" landing in Photos) has not been checked on a physical iPhone. If iOS refuses the share, the download fallback still saves a file.
- **Pets:** feeding bowls, toys and beds as shop items are not done yet, and eating is not animated. Roaming (#15) is separate. The sleep and play frames are simple (the doe's sleep pose is the least convincing) and can be redrawn later without code changes.
- **Economy:** the garden (#9) and extra property types (#27) don't exist yet, so those counts stay assumptions.

| PR | Title | Closes |
|---|---|---|
| #51 | Economy checked against the catalogue | #14 |
| #52 | Pat and play with pets | #11 |
| #54 | Save photos to your phone | #53 |
| #56 | Pet sleeping and playing animations | #16 |

---
## 3 November 2026

This is the biggest update since launch. It improves photos and posting, reorganises the room screen, adds three mini-games, makes notifications more useful and more personal, gives nudges ten new options, and (with #49) adds 113 pieces of furniture to buy. It is eleven pull requests, eight database migrations (0012 to 0019) and a server update.

**Contents:** [Highlights](#highlights) · [Photos and posting](#photos-and-posting) · [The room screen](#the-room-screen) · [Mini-games](#mini-games) · [Notifications and nudges](#notifications-and-nudges) · [Furniture](#furniture) · [Economy](#economy) · [Under the hood](#under-the-hood) · [Deployment](#deployment-notes) · [Known limits](#known-limits-and-follow-ups) · [Pull requests](#pull-requests-and-issues)

### Highlights

| Area | What changed |
|---|---|
| Photos | Sharper feed photos, a full-screen post screen, a swipeable gallery with zoom and quick hearts |
| Room screen | Four loud corner buttons replaced by a quiet room chip and one dock |
| Mini-games | Memory match, Tic-tac-toe and Word guess, with a small shared coin reward |
| Notifications | Reliable "your partner posted" pushes, hungry-pet alerts, and little surprise messages |
| Nudges | Ten presets (was four), grouped, with icons and recents |
| Furniture | 113 new items across the kitchen, bedroom, bathroom, study and living areas |
| House | Rename your house from Settings |

---

## Photos and posting

### Sharper photos in the feed (#38)

**The problem.** The feed showed a small 400-pixel preview on a screen that needs about 1,050 pixels, so every photo was stretched about two and a half times and looked blurry.

**What you get now.** Each post keeps three versions of the photo:

| Version | Size | Used for |
|---|---|---|
| Full | 1600 px, quality 0.85 | The gallery and zoom |
| Feed | 1080 px, quality 0.85 | The feed, sized for a phone at 3x |
| Thumbnail | 400 px, quality 0.7 | A blurred placeholder while the feed image loads |

- The feed shows the blurred thumbnail first and swaps in the sharp image when it arrives. The space is reserved, so nothing jumps while photos load.
- Photos are scaled down in steps with high-quality smoothing, which keeps text and edges crisp.
- Posts made before this update have no feed image. They fall back to their full photo, so nothing breaks.
- Storage: roughly 0.7 to 1 MB per post, so about 550 to 800 MB a year at two posts a day, against the 1 GB free tier. Worth watching.

### A better post screen (#40)

The old half-height sheet is now a full-screen post screen.

- **Post stays reachable.** The Post button sits in a bar that follows the visible area, so it stays above the iPhone keyboard. The photo gets all the remaining room.
- **Camera and library are separate buttons.** Before, the camera was forced, so you couldn't post an existing photo. Now you can.
- **Retake and Choose another** are one tap away.
- **Progress is visible.** A bar shows preparing, uploading and saving.
- **Failures are forgiving.** If a post fails, your photo and caption stay so you can try again. Closing with a typed caption asks before discarding it.
- **Small touches:** Enter posts, the caption field is 16 px so iPhone doesn't zoom, and a counter appears near the character limit.

### A gallery for your photos (#41)

Tapping a photo used to open a single viewer that closed on any tap. It is now one gallery for the whole feed.

- **Swipe left and right** between all the visible photos, with a position counter ("3 / 12"). On a computer, arrow keys and side buttons work.
- **Pinch to zoom and drag to pan**, with limits so you can't drag the photo away. A Zoom button helps people without a touch screen. While you're zoomed in, sideways swiping is off so panning doesn't change the photo.
- **Swipe down to close**, with the backdrop fading as you drag. There is also a Close button, and Escape works.
- **Tap once** hides or shows the controls. **Double tap** sends a quick heart. It never removes a heart you already gave, and does nothing on your own photo.
- **A bottom bar within thumb reach** shows the author, time, caption and the five reaction buttons, each at least 44 px. On your own photo it shows who reacted with what, live.
- **Neighbouring photos are ready.** The photos either side are prepared in advance, and the feed image appears instantly under the full photo, so you rarely see "Loading".
- **Accessibility:** the page behind doesn't scroll, focus moves into the gallery and back on close, Tab stays inside, and the arrow keys and Escape keep working.

### Calmer reactions and a steady feed (#41)

- Cards show a short summary of what's been given and one **React** button that opens the five reactions. The full reaction bar lives in the gallery.
- **A bug fixed on the way:** a post that arrived live was always placed first, even when it was older, so two people could see the same day's photos in different orders. The feed now keeps a strict newest-first order.

### Reliable "your partner posted" notifications (#39)

Your partner's first photo of the day notifies you, whether or not you've posted yourself (if notifications are on and the app isn't in front).

- **Faster, more dependable sending.** The server now answers the database straight away and sends in the background. Before, it sent every push first, and one send timed out after 4.6 seconds. The database's wait was also raised from 5 to 8 seconds as a margin.
- **A retry.** A failed send is tried once more.
- **A record of every attempt** (sent, gone, failed, no subscription, and how many tries) in a private log table, so a missed push can be diagnosed.
- **Wording and destination depend on you.** If you haven't posted yet: "Post yours to see it." and tapping opens the Quests tab. If you have: "Come and see." and tapping opens the Feed.
- **No more dead end.** While your partner's photo is hidden by the post-first rule, the feed shows a card ("Ben posted today's photo. Post yours to see it.") with a **Take your photo** button, instead of "No photos yet".

---

## The room screen

### One dock instead of four loud buttons (#42)

The room screen had a pink button in every corner: Rooms, Games, Nudge and Edit room. They had been added one feature at a time and all looked equally important, so none stood out.

- **Rooms is a quiet chip** at the top left, showing a small house, the room's name and an arrow. It tells you where you are rather than demanding a tap.
- **Nudge, Games and Edit move into one dock** above the tab bar, each with an icon and a label, in the thumb zone. Nudge appears once a partner has joined, and Games once games exist.
- **On a short landscape screen** the dock becomes a vertical strip on the right, where the room leaves empty space, so it never covers furniture.
- **Edit mode:** the dock gives way to the editing toolbar. Inventory, Place, Flip, Store and Cancel are quiet, and **Done** is the one pink button, moved to the bottom right.
- **Pink means "the main action"**, nothing else. In normal mode nothing is pink.
- Every target is at least 44 px, and nothing overlaps at phone widths from 320 to 430 px or in landscape. The accessible names are unchanged.

### Rename your house (#36)

- In **Settings, under Room**, tap **Rename**. Type a new name (up to 40 characters) and Save. Enter saves, Escape cancels, and an error keeps what you typed.
- Save is disabled while the name is blank, unchanged or invalid.
- The database now enforces the rule too: names are trimmed and must be 1 to 40 characters with no control characters. Before, either partner could write any text into the name directly.

---

## Mini-games

Open **Games** from the dock. Rounds are shared, played on your own time, and compared when you've both finished.

### How rounds work (#8)

- **One shared round per game at a time.** You both play the same round when you each get to it. The round finishes when you've both played.
- **48 hours at most.** A round your partner never plays expires, so it can't block the game.
- **Coins:** 5 coins for each round you play, win or lose, capped at 20 coins a day each. Coins go to the shared house wallet, so there is no winner bonus.
- **Offline:** you can play score games offline. The score is kept on your device and sent when you reconnect. Starting a game offline gives a practice round that records nothing and pays nothing. Turn-based games need a connection.
- **The Games sheet** lists each game with its status, your head-to-head record, your best score, and "game coins today: x of 20".
- **Alerts:** "Ben played. Your turn to beat it.", "Ben finished the round. See who won.", "Ben made a move. Your turn.", and, for finished turn games, "Ben won. Good game!" or a draw message.

### Memory match (#17)

Sixteen cards, eight pairs. Tap two cards: a match stays up, and a wrong pair turns back after 0.8 seconds.

- **Score = moves**, so fewer is better. The best possible is 8. Equal moves is a tie.
- **Same board for both of you.** The cards are dealt from the round's server seed, so the game is fair.
- The eight pictures (heart, star, moon, sun, leaf, drop, bolt, mushroom) are original pixel art that differ in shape as well as colour. Tap targets are 44 px or larger.

### Tic-tac-toe (#18)

- Whoever starts is **X** and moves first. Tap an empty square on your turn; then it's your partner's turn, and it can wait until they next open the app.
- Three in a row wins, in any direction. A full board with no line is a draw.
- Moves show live when you're both looking. You can't move out of turn, and two taps at once can't make two moves.
- **The database checks every move** and decides the result, so there is nothing to cheat. When a game ends, **both players** get the round's coins.
- **Play again** starts a new board without leaving the game. The winning line is highlighted, and X and O differ in shape, so colour is never the only cue.

### Word guess (#19)

- Guess a secret five-letter word in six tries. After each guess, letters show **green** (right place), **yellow** (in the word, elsewhere) or **grey** (not in the word). Green and yellow also differ by border style, so it works without colour.
- You and your partner get the **same word** each round, guessing privately.
- **The server keeps the word secret.** It scores every guess, and your phone never receives the answer until your own round is over. Your partner's guesses stay private too.
- Fewer guesses wins. Not solving it scores 7. Equal is a tie. After both of you have finished, **New word** starts another.
- Guesses must be real words from a built-in list of about 14,000. Anything else is refused before it costs you a try.
- **Difference from the original idea:** the word changes **per round**, not per calendar day, so you can play again whenever you like.

---

## Notifications and nudges

### Hungry pets (#12)

When a pet's fullness drops below 30%, you **both** get one gentle message ("Mochi is getting a little hungry. A snack would be lovely."). You're told again only after the pet has been fed and gets hungry again. If several pets get hungry at once, you get a single combined message.

### Little surprises (#12)

Now and then, at no fixed time, one of you gets a short warm message such as "Mochi misses you! Come say hi." or "Your streak says hello." Each hour, every room has about a one-in-four chance of one message to one person, and the same message is never sent twice in a row. Messages that mention a pet or your partner use their real names.

### Ten nudges (#47)

The nudge sheet now has ten messages in three groups, each with a small pixel icon:

| Group | Messages |
|---|---|
| Affection | Thinking of you · Miss you · Hug · Kiss · Love you |
| Support | You've got this · Drink some water |
| Through the day | No photo yet? · Good morning · Goodnight |

- The **last three you sent** appear first under **Recent** (kept on your device only).
- **No photo yet?** opens your partner's Quests tab from the notification.
- You still can't type your own message, and your partner only gets it if they've turned notifications on.

---

## Furniture

(#49, closes #2.) 113 new things to buy for the kitchen, bedroom, bathroom, study and living areas, taking the catalogue from 50 to 163 entries.

- **Kitchen:** fridges, stoves, counters, sinks, wall cupboards, dining tables and chairs, a bench, a coffee station, a water cooler, a window.
- **Bedroom and study:** double and single beds, wardrobes, dressers, dressing tables, nightstands, rugs, fairy lights, mirrors, desks and chairs.
- **Bathroom:** bath, toilet, basin, cabinet, mat.
- **Prices:** the new items follow the existing price bands. The ten new mats and wall decor were set to the 25-coin minimum. Your existing items, the starter items, the room limits and the expansion prices are unchanged.
- **Credits:** the artists are named in Settings, with a link to the sources and permissions.
- Study is a decorated bedroom rather than a new room type. Independent room themes are still tracked in #7.

---

## Economy

(#30, part of #14.) No coin or price changes in the app. This adds the numbers behind them:

- **Price bands** per kind of item: furniture 15 to 180, floor decor 20 to 45, rugs 25 to 60, wall decor 25 to 60, food 5 to 12, eggs 50. Tests check that every purchasable item sits in its band and name any that don't.
- **An income model** (`npm run economy`) estimates how long furnishing takes:

| Couple | Coins a day | One room | Whole house |
|---|---|---|---|
| Devoted (both post and play daily) | 87 | 6 days | 44 days |
| Typical | 46 | 11 days | 83 days |
| Casual | 24 | 20 days | 156 days |

- Mini-games are about 46% of a devoted couple's income at the cap, which is why the daily cap stays modest.
- `docs/ECONOMY.md` explains how coins come in and how to price a new item.

---

## Under the hood

**Database (migrations 0012 to 0019)**

| # | What it adds |
|---|---|
| 0012 | Notification bookkeeping: hungry-pet flag and last fun message (server-only columns) |
| 0013 | Mini-game framework: games, sessions, scores, rewards; start, score and coin functions |
| 0014 | Memory match game entry |
| 0015 | Feed image per post, with a storage rule so posted images can't be deleted |
| 0016 | Private notification log |
| 0017 | House name rules (trimmed, 1 to 40 characters, no control characters) |
| 0018 | Tic-tac-toe move checking, win and draw detection, payouts |
| 0019 | Word guess: the answers, guesses, scoring and the secret-word rules |

All new tables are locked to server and database functions; signed-in users can only read what they should.

**Server**
- New jobs for hungry pets (every 30 minutes) and fun messages (hourly), and a webhook for game events.
- The "partner posted" webhook answers at once and sends in the background, with one retry and full logging.
- Ten nudge presets, with the wording and recipient fixed on the server.

**Tests and tooling**
- A flaky WebKit resize test was fixed (#32). It was a race in the test itself, not an app bug: 20 of 20 runs now pass.
- Every feature has unit and component tests, SQL tests, real-database integration tests and two-account browser journeys on Chromium and WebKit.
- A hash-checked, rebuildable pipeline produces the furniture sheet, and a CI check fails if the catalogue and its SQL drift apart.
- Licences and credits for all new art are kept in the repository.

---

## Deployment notes

Everything below was done on 3 November 2026, in this order.

1. **Database:** migrations 0012 to 0019 were applied to the live database before the code that needs them was merged. Each was rehearsed first in a transaction that was rolled back.
2. **Merges:** the PRs were merged to main one at a time, in dependency order, each after its checks passed.
3. **Catalogue:** the furniture catalogue SQL was applied after #49 merged. The 50 existing rows were checked and are unchanged, and 113 new rows were added (163 in total, 151 purchasable).
4. **Server:** the updated server was vendored into the `ai-digest` repo and deployed. A probe of the new game-turn endpoint confirmed the new code is live.
5. **Scheduled jobs and triggers:** `push_hooks.sql` was re-run with the real server URL and secret. The hungry-pet job (every 30 minutes), the surprise-message job (hourly) and the daily reminder are scheduled, the game-event triggers exist, and the quest trigger now waits 8 seconds.
6. **Apps already open:** older versions ignore furniture they don't know about, so nothing breaks. Reopen the app to get the update.

## Known limits and follow-ups

- **Notifications:** no quiet hours, per-type opt-out or rate limits yet.
- **Memory match scores** are reported by the phone (accepted trade-off; the 20-coin daily cap limits what cheating could earn). Tic-tac-toe and Word guess results are decided by the server.
- **Furniture:** physical iPhone checks and mixed-version testing remain release gates, and the example screenshots predate the ten price changes.
- **Not in this release:** pets doing more (#11, #16), together moments (#23), furniture hooks for pets and games (#24), the rest of the economy work (#14), and the area, rotation, wardrobe and garden work in their own issues.

## Pull requests and issues

| PR | Title | Closes |
|---|---|---|
| #29 | Automatic notifications | #12 |
| #30 | Economy model and pricing guide | part of #14 |
| #31 | Mini-games framework | #8 |
| #32 | Fix a flaky resize test | |
| #33 | Memory match | #17 |
| #43 | Photos and notifications | #38, #39, #40 |
| #44 | Photo gallery, reactions, house rename | #36, #41 |
| #45 | Room screen controls | #42 |
| #46 | Tic-tac-toe and Word guess | #18, #19 |
| #48 | More nudges | #47 |
| #49 | Room furniture | #2 |
