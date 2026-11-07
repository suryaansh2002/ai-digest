# Issue #61: pet play progression (design plan)

Issue: [#61](https://github.com/suryaansh2002/pocket-home/issues/61)

Branch: `feature/61-pet-play-progression`, created from main after #79/#80 (2026-11-07).

## Status and scope

Phase 1 (this document) was design only. The user approved it on 2026-11-07
with these decisions: the pet returns **onto the thrower's tile**; when it
cannot return the ball the ball is **removed immediately**; character poses are
split into [#81](https://github.com/suryaansh2002/pocket-home/issues/81). The user approved one branch and one PR for the first three phases below, with character
pat/throw poses split into their own follow-up issue because they need new art.

| Phase | Scope | Art needed |
| --- | --- | --- |
| 1 | This design; approval before code | none |
| 2 | Return the ball (host-owned carry and release) | none: reuse the pixel ball |
| 3 | Species reactions | none if existing sheets and transforms suffice (to verify) |
| later | Character pat/throw poses, new species frames | yes: separate issue, source and licence review |

## What the code does today (verified in the repo)

- `RoomScene.throwBall()` calls `PetsLayer.addBall()` locally and sends a
  `localPetFx` of kind `ball` (`tile`, `from`, `area_id`). The partner's
  `onPetFx` calls `addBall()` with no catch callback.
- Each `Ball` is a purely local visual keyed by pet id, with a 12 s lifetime.
  `petBallPose()` animates flight and bounce from `from` to the tile.
- Only the **pet host** (`isPetHost`: the smaller user id, or you when alone,
  or a client that has heard nothing from the host for 3 s) calls `startChase()`
  and decides the catch by distance (`CATCH_PX`). The non-host sees the pet only
  through the host's ~2 Hz `PetState` packets (`x, y, dir, anim, sleeping,
  playing`) and eases toward them.
- A catch removes the ball, fires the thrower's `onCatch` (sound, coins
  interaction) and calls `caught()` (joy, sparkle, short `play`).
- Nothing is written to the database per frame; `interactWithPet()` is the only
  persisted effect.

## Proposed play sequence

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Chase: ball lands (host startChase)
    Chase --> Carry: pet reaches ball tile
    Chase --> Idle: ball expires or path blocked
    Carry --> Release: pet reaches return point
    Carry --> Release: carry timeout / return unreachable (drop in place)
    Release --> Idle: ball visible 0.4 s, then removed
```

The host owns the sequence. A `carry` field is added to the host's per-pet
state; no new channel and no database write.

### Ownership and sync

- `PetSim` gains `carrying: boolean` (host only). `PetState` gains optional
  `carrying?: boolean`. Old clients ignore it; old hosts never send it, so a new
  non-host client simply never draws a carried ball (graceful fallback, same
  pattern as `playing?`).
- On the **host**, a catch no longer removes the ball: the layer converts it into
  a carried ball attached to the pet and plans a path to the return point.
- On the **non-host**, the local ball is removed when the host reports
  `carrying: true` for that pet (it was caught), and a carried ball is drawn
  attached to the pet's interpolated position for as long as `carrying` is true.
  When it flips to false the ball is placed where the pet stands (release).
- The thrower's `onCatch` still fires at the catch, as today. Carry and release
  add no extra coins or interaction records.

### Return destination

The pet returns to the **thrower's position at the moment of release**, not at
throw time, because people move.

| Situation | Behaviour |
| --- | --- |
| Thrower in the living room | Walk onto the thrower's current tile (decided by the user); release there. |
| Thrower moves during the carry | Re-target when the thrower's tile changes, at most once a second, so paths are not recomputed per frame. |
| Thrower is not in the pets' room (switched room, left, disconnected) | Do not chase the person: drop the ball at the pet's current tile and go idle. |
| Return tile unreachable / blocked by new furniture | Same fallback: drop in place. Existing blocked-tile recovery in `stepPet` stays. |
| Carry takes too long (> 10 s) | Drop in place. Bounded, so a pet can never carry forever. |
| Host changes mid-carry (handoff, reconnect) | The new host has no carry state: the carried ball is dropped and removed, pet goes idle. A ball vanishing is acceptable; a frozen pet is not. |
| Pet removed or scene torn down | Carried ball destroyed with the pet entry and in `destroy()`. |
| Pat or second throw during a carry | A new throw replaces the old (as `addBall` already removes the previous ball for that pet). A pat plays its short reaction, then the carry resumes, following the `p.play` priority rule fixed in #62. |

Character controls are never locked: the return is only the pet's route.

### Where the ball sits while carried

Phase 2 draws the ball just above the pet's head for every species and direction
(bobbing one pixel; still with reduced motion). Per-species mouth offsets were
**not** measured: that needs a look at every sheet, and the head position reads
clearly at all sizes. Mouth offsets can be added later as data in
`petsMeta.json` if the head position looks wrong on a device.

### Reduced motion

With reduced motion the pet still walks back (it is movement, not decoration) but
the release has no bounce, and the carry bob is off.

### Resources

At most one carried ball per pet, created on catch and destroyed on release,
replacement, expiry, pet removal or scene teardown, reusing the existing
`petBallTexture`. No new textures in phases 2 and 3.

## Phase 3: species reactions (done)

Finding: all 12 species share the **same generic derived play row** (bounce,
squash, mirror, from `process_pets.py`; see docs/ASSETS.md), so the species
could not look different without new frames. Distinct reactions are therefore
drawn in code, in `frontend/src/game/petReactions.ts`, with no new art:

| Family (variants follow) | Reaction |
| --- | --- |
| Dog | Tail wag: quick side-to-side shake with a small hop |
| Fox | Pounce: crouch, then spring |
| Squirrel | Two quick hops |
| Frog | One big hop, squashed on take-off and landing, stretched at the top |
| Doe | Gentle prance with a little sway |
| Owl | Flutter: lifts off and shivers (a small turn and shake) |

Every family starts and ends at rest, stays within 8 px of lift, 2 px sideways,
8 degrees and 0.8x to 1.15x scale (unit-tested), and unknown future species hop
like a dog. Reduced motion shows no body motion, as before. A true tail wag or
wing frames would need new artwork: that remains in
[#81](https://github.com/suryaansh2002/pocket-home/issues/81).

## Tests

- Simulation: catch → carry → release; thrower moves; thrower leaves the room;
  unreachable return; carry timeout; host handoff; repeated cycles; pat during a
  carry.
- Layer: carried-ball lifetime and cleanup (replacement, pet removal, teardown),
  reduced motion, non-host rendering from `carrying`.
- Browser: both players see the carry and release in Chromium and WebKit, with
  the native-touch path from #60, plus room-switch during a carry leaking
  nothing into another room.
- Full local gate on the exact commit. Hosted Actions stays off.

## Still open

**Physical iPhone/PWA acceptance** cannot be performed here; it stays listed as
unperformed until the user tests it.

## Not in this PR

Character pat/throw poses and any new artwork; #15 roaming; #21 and #24 pet
furniture hooks. Release notes are added when the PR merges.
