# Issue #112: welcome home (design for review)

Issue: [#112](https://github.com/suryaansh2002/pocket-home/issues/112)

Branch: `feature/112-welcome-home`, from main (2026-11-13). Design reviewed and approved by the user the same day.

## What the issue asks for

A genuine arrival should feel warm **inside the room**: an available pet walks up to the person who just arrived,
and there is a small, deliberate partner wave. No new notifications (that is #98, which is merged and untouched).

## What exists today (verified in the repo)

- **Arrival logic (#98).** `frontend/src/data/arrival.ts` waits 4 s after the realtime connection, then decides.
  It already separates a real arrival from a reconnect: a tab tries at most once per 10 minutes, only while the
  page is visible and online. Today it acts only when the partner is **not** here (it sends the push). The case
  this issue needs is the opposite branch: the partner **is** already here.
- **Pet effects.** `PetFx` (`petsNet.ts`) is the existing "moment between a person and a pet" broadcast, with kinds
  `pet` and `ball`. `acceptPetFx` rejects any other kind, so an old client simply ignores a new kind.
- **Pet simulation is host-owned.** One phone (the smaller user id, or whoever is alone) runs the pets and
  broadcasts their positions about twice a second. The other phone follows. The ball-return code (#61/#82) already
  has everything a greeting needs: a host-only path to a person (`pathNear`), a joy reaction (`caught`), bounded
  cancellation, and handing over cleanly if the host changes.
- **Pets live only in the living room**, so a greeting only makes sense for someone who arrives in that room.

## Proposed behaviour

### 1. The pet greets an arrival (automatic, no setting)

- **Trigger:** after the 4 s presence wait, if I am here, visible, online, in the living room, and my partner **is**
  already here, and this tab has not greeted in the last 10 minutes (the same gap as #98), my phone sends one
  `greet` effect carrying where I stand. A reconnect or background resume inside that gap does nothing.
- **Who walks the pet:** only the pet host. If I am the host I start it locally; if my partner is, the effect
  tells them to. The other phone sees the walk through the normal host position packets, so both players see the
  same thing with no new sync.
- **Which pet:** at most one, the nearest awake pet that is idle (not sleeping, playing, chasing a ball or carrying
  one). None available means nothing happens.
- **What it does:** walks to a free tile beside the arriver using the same valid-path code as the ball return,
  shows the existing joy reaction (heart), then goes back to its normal routine. It never teleports and never
  touches character movement or input.
- **Always bounded:** it stops at once if a ball is thrown or the pet is patted (those win), the arriver leaves or
  switches room, the pet is removed, the connection drops, or after 8 seconds. A host change mid-walk just leaves
  the pet standing, which is harmless.
- **Reduced motion:** the pet still walks (it is movement), with no hop; the heart is static.
- **Dedupe:** the host remembers the last greeting per arriver, so a repeated or late effect is ignored.

### 2. A deliberate partner wave

- **How:** tap your partner's avatar (like tapping a pet) and a small action appears with **Wave**. It is also in
  the same lists as other actions for people who cannot hit a small avatar (no canvas-only control).
- **What both people see:** a 👋 bubble above the sender's avatar for about two seconds, with a gentle bob (static
  with reduced motion). It is not tied to any character, so all eight character families look the same and no new
  character artwork is needed. A quiet existing sound only if sound is on.
- **Limits:** at most one wave every 3 seconds, ignored if the partner is offline or in another room. It is a
  broadcast moment only: nothing is saved, no coins, no notification.

### What is deliberately not here

A drawn hand-wave pose per character (that is character art, tracked with #81), a setting to turn greetings off,
greeting a pet that is asleep or in another room (#15), and any persisted data or server change.

## Data and compatibility

No database, server or catalogue change. Two new optional broadcast kinds (`greet`, `wave`). An older app ignores
them (`acceptPetFx` and the wave channel reject unknown kinds), so a mixed pair of versions is safe.

## Tests planned

- **Unit:** acceptance of `greet` and `wave` packets (malformed, echo, wrong room, stranger); the arrival gate for
  the "partner is here" branch (cold open greets once; reconnect, hidden page, no partner, offline and the 10 minute
  gap do not); the pet greeting (host starts, picks the nearest idle pet, walks beside the arriver, joy, returns;
  cancels on ball, pat, leave, removal, 8 s; ignored by a non-host; host handoff leaves it harmless); wave limits.
- **Browser, Chromium and WebKit, two players:** one opens the app while the other is home, the pet walks to the
  arriver on both phones and goes back, and the walking keys, a throw and seating still work straight afterwards;
  tapping the partner and Wave shows the bubble on both; reduced motion. Screenshots of the greeting and the wave.
- Full local pre-PR gate on the exact commit. A real iPhone is not checked here and stays listed as open.

## Decisions (2026-11-13, from the user)

1. **Wave:** an emoji bubble (no character art; real wave poses stay with #81).
2. **Greeting:** automatic, no setting.
3. **Which pet:** the nearest idle pet only.

Implementation proceeds on this plan, on this branch, with one PR and the standing exact-commit local gate.
