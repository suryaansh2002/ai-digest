# Issue #3: furniture rotation and interaction audio — design and phase tracker

Issue: [#3 — rotate furniture while keeping flip](https://github.com/suryaansh2002/pocket-home/issues/3)

Branch: `feature/3-furniture-rotation`, created from `main` at `3507f11`.
Plan date: 2026-11-03 (Singapore).

**Status: Phase 6 full local acceptance in progress; physical device/listening outcomes remain unperformed.**
The approved plan is committed/pushed as `7d11889`. See
[Phase 1 evidence and review](ISSUE_3_PHASE_1_FOUNDATION.md): native sofa views,
pose types/helpers/tests and a shared sound palette/local audition page are ready.
On 2026-11-04 the user accepted the sofa artwork and requested clearer/more
sounds after reporting quiet previews. [Audio review 2](ISSUE_3_AUDIO_REVIEW_2.md)
adds 69 balanced WAV choices, measured PCM and real muted-browser playback checks.
That foundation was approved and pushed as `ac64a6d`. The subsequent
[scouting report](ISSUE_3_SCOUTING.md) adds candidates for 11 existing furniture
types and 21 more action-sound options (90 review clips total), with full
150-item coverage and remaining gaps. These additional finds await review.
The user subsequently authorized Phase 2 and sequential disposable database
tests. Main `3b70ff7` was merged as `28d3246`; migration 0021 adds the versioned
placement contract, protected pose writes and off-by-default house controls.
[Phase 2 evidence](ISSUE_3_PHASE_2_DATABASE.md) records implementation and results.
The user then authorized Phase 3. Its shared engine, 35 selected original WAVs,
volume/footsteps preferences and lifecycle/resource controls are implemented;
[Phase 3 evidence](ISSUE_3_PHASE_3_AUDIO.md) records actual checks, approved service
cleanup and the Windows WebKit native-audio gap. Phase 4 now registers the two
approved sofa view sets and uses their poses throughout scene geometry, with
optional local footsteps. [M4 results](ISSUE_3_PHASE_4_SCENE.md) include native
screenshots and checks. Phase 5 now adds Rotate/draft controls, modern full-pose
saves, monotonic sync, v3 offline copies and semantic gameplay owners.
[Phase 5 evidence](ISSUE_3_PHASE_5_CONTROLS.md) tracks verification; physical
listening remains unclaimed.

The [audio audit and design](ISSUE_3_AUDIO_AUDIT.md) records existing sounds,
missing feedback, proposed cues, controls and audio-specific acceptance checks.

Keep this issue on one branch and in one PR. Review each phase before starting
the next. Ask before starting temporary test services or an interactive preview.
On 2026-11-03 the user approved this revised design, authorized committing and
pushing it, and asked to begin Phase 1. Later phases retain their review checkpoints.

## 1. The idea in plain language

Furniture can have several drawings: front, side and back. Rotate chooses the
next available drawing. Flip still mirrors the chosen drawing horizontally.

```mermaid
flowchart LR
    Front["Front drawing"] --> Side["Side drawing"]
    Side --> Back["Back drawing"]
    Back --> Other["Other side drawing"]
    Other --> Front
```

That example has four views. A piece with only two genuine views cycles between
those two. A piece with one view has no Rotate action. We must inspect the art
before deciding which real items can rotate.

**We choose another picture; we do not turn the existing pixel picture sideways.**
The room uses a three-quarter view, so turning a flat bitmap 90 degrees would
make the furniture look tipped over. Native alternate drawings keep its style.

Rotation costs no coins and does not create another inventory item. Furniture
prices, free starters, house limits and room expansion rules stay the same.

Add short sounds that make actions feel responsive: a soft furniture movement
cue, a turn/flip cue, a card flip, a pet interaction and an appropriate game
result. Keep sounds optional and quiet. One successful action should not cause
multiple reward jingles. Footsteps are an optional, off-by-default addition;
background music and shared musical furniture are future work.

## 2. What the player does

```mermaid
flowchart TD
    Edit["Open Edit and select furniture"] --> Art{"Another view exists?"}
    Art -->|No| Keep["Keep the existing controls"]
    Art -->|Yes| Rotate["Tap Rotate"]
    Rotate --> Fits{"Does the new floor space fit?"}
    Fits -->|No| Stay["Keep the old direction and explain why"]
    Fits -->|Yes| Save["Show the new direction and save"]
    Save --> Partner["Partner sees the change"]
```

- Keep the current Selected/Placing name chip and Flip/Store/Done controls.
- Offer Rotate only for furniture with approved alternate views, when rotation
  is enabled for the house. Disable mutation controls offline or during its save.
- Rotating a selected, placed item keeps its **top-left tile** fixed. It does
  not automatically slide the item elsewhere to make it fit.
- If the new footprint overlaps another object, leaves the room, covers an
  avatar or seals a path, retain the old pose and show a short reason.
- During inventory placement, Rotate changes the preview. Place saves the whole
  result; Cancel discards that draft. Keep its saved flip/direction when taking
  a piece out of storage. Grouped inventory and shop icons remain base-view icons;
  the preview shows the actual chosen instance.
- A failed save reverses only our own optimistic change. This is failure/cancel
  recovery, not a new general Undo/Redo history feature.

## 3. A picture and its floor space must agree

An item may look tall while using a small patch of floor. Rotating its occupied
rectangle changes which tiles it covers:

```text
Base view: 2 tiles wide, 1 deep       Quarter turn: 1 wide, 2 deep

       +----+----+                           +----+
       | A  | B  |                           | A  |
       +----+----+                           +----+
                                            | B  |
                                            +----+
```

One shared helper will calculate the chosen drawing and occupied rectangle.
The preview, placed picture, selection outline, hit testing, blocked walking
tiles, collision checks and drag anchor all use that same answer.

```mermaid
flowchart TD
    Input["Item type + direction + flip"] --> Resolve["Shared item-pose helper"]
    Resolve --> Picture["Correct image sheet and drawing"]
    Resolve --> Space["Correct occupied tiles"]
    Picture --> Draw["Room picture and preview"]
    Space --> Draw
    Space --> Rules["Bounds, overlap and walking checks"]
    Space --> Select["Selection, taps and dragging"]
```

Both the proposed item **and every already-placed item** must use their resolved
footprint. Updating only the candidate would leave collision/walking checks wrong
around furniture that was rotated earlier.

## 4. What is saved

An owned item already stores its identity, room, position, placed/stored state
and flip. Add its rotation and a small placement version counter.

```text
One item
  identity:          the same item ID and catalogue key
  location:          house ID, room/area ID, x and y
  appearance:        rotation + flipped
  placement state:   placed or stored
  placement version: increases when its saved pose changes
```

Proposed rotation values are `0`, `90`, `180`, `270` degrees relative to the base
view. They identify artwork/floor orientation, not a bitmap transform.

- Existing items and new purchases start at `rotation = 0`.
- A 90/270-degree orientation swaps base footprint width/height. A 0/180-degree
  orientation retains them. Alternate art must fit that physical interpretation.
- Store/re-place keeps the same item, rotation and flip; stored items still have
  no room coordinates/area, following today's invariant.
- Save the complete pose in one database transaction. Do not save the picture's
  direction separately from its location or flip.

### Catalogue: one furniture type, several drawings

Keep `frontend/src/game/catalog.ts` as the source of truth. Existing `sprite`,
`spriteSheet` and `footprint` remain the base/zero view. Add optional `facings`
for supported nonzero angles, each pointing to a native sprite rectangle and
optional sheet. An omitted sheet inherits the item's base sheet.

```text
Example schema only — this is not a claim that this art has been found:

Furniture entry
  base:       drawing A, footprint 2x1
  facings:
    90:       drawing B
    180:      drawing C
    270:      drawing D

Available rotations = 0 plus the supplied facing angles.
Can rotate = more than one available angle.
```

Derive capability from facings rather than storing a second boolean that can
disagree. Most current entries will remain unchanged with only angle zero.
Keep image coordinates out of the database; generate a server allowlist of
supported angles from the same catalogue (`catalog.allowed_rotations`).
`catalog:sync` and `catalog:check` must cover the new generated field.

### Flip and rotation have one clear order

Choose the rotated view/footprint first, then mirror that view horizontally if
`flipped` is true. Flipping does not swap the footprint dimensions or reset rotation.

Future sit/sleep spots (#21) can use the same coordinate convention: rotate a
base tile offset clockwise within the base rectangle, then mirror its x-position
inside the rotated rectangle. This issue documents/tests that convention; it
does not add seating, sleeping or interaction UI.

## 5. Saving and sharing safely

React controls the buttons. The data layer saves. Phaser draws. Reuse the existing
Supabase items channel; no new service, per-frame network calls or FastAPI dependency.

```mermaid
sequenceDiagram
    participant Player
    participant UI as Edit controls
    participant Rules as Shared pose/placement rules
    participant Data as Item data layer
    participant DB as Supabase
    participant Partner
    Player->>UI: Rotate
    UI->>Rules: Check the next supported pose
    Rules-->>UI: Valid pose
    UI->>Data: Save pose + expected placement version
    Data->>UI: Show optimistic pose; mark this item busy
    Data->>DB: One placement RPC
    DB->>DB: Check membership, room, angle and version
    DB-->>Data: Saved item + new version
    DB-->>Partner: Existing Realtime item update
```

### When two people edit the same item

```mermaid
flowchart LR
    Read["Both saw version 4"] --> A["First valid save becomes version 5"]
    A --> B["Second save still expects version 4"]
    B --> Conflict["Refresh the item and ask the player to try again"]
```

Propose compare-and-save for the new placement contract. Once the house requires
contract 2, all placement writers must use it. The pre-activation legacy wrapper
retains its existing zero-angle save semantics. This is a narrow change to item placement,
not a new versioning system for all app data.

- Continue the existing house-first lock order; check the item under that lock.
  Consistent ordering follows PostgreSQL's [row-lock/deadlock guidance](https://www.postgresql.org/docs/16/explicit-locking.html).
- A server-maintained `placement_version` changes with any saved pose mutation.
  Members cannot edit the counter themselves.
- Send an absolute target angle/pose, not a command to increment the angle. After
  a timeout, re-read and reconcile; do not blindly rotate again or replay a stale
  pose with a newer version.
- Disable/serialize changes to the same item while its request is pending,
  including drag completion, Flip, Store and Rotate. Different items can stay usable.
- Ignore late responses after logout, house/area changes or a newer item update.
  Rollback only while our own optimistic object is still current; then refresh
  canonical data on conflicts/uncertain outcomes.

The server validates membership, ownership, area association, supported angles,
feature availability and version conflicts. The existing geometric placement
rules remain shared client logic for this issue. Moving all collision/pathfinding
rules to SQL is separate scope; cross-player collision races are not claimed fixed.

## 6. Database and older-app compatibility

Proposed additive schema:

| Location | Addition | Purpose |
| --- | --- | --- |
| `items` | `rotation`, default 0 | Keep each item's direction |
| `items` | `placement_version`, default 0 | Detect stale saves |
| `catalog` | `allowed_rotations`, default `[0]` | Reject unsupported views on the server |
| `rooms` | `furniture_rotation_enabled`, default false | Hold/release the Rotate feature |
| `rooms` | `furniture_contract_version`, initially 1 | Keep legacy writes blocked once the new contract is required |

Use a new, explicitly named RPC such as `set_item_placement_v2`; do not create
ambiguous PostgREST overloads. It accepts the full existing placement plus rotation
and expected placement version. Keep the existing seven-argument RPC as a checked
legacy wrapper while the house remains on contract 1.
See [PostgREST function dispatch and overloading](https://docs.postgrest.org/en/stable/references/api/functions.html#overloaded-functions);
refresh its schema cache when the new function is introduced.

The migration removes direct authenticated pose-column updates: current main
already uses the placement RPC. Pre-RPC clients must update. Both legacy and new
RPC paths use consistent locks/version increments. On contract 2 the legacy RPC
rejects writes, so an older client cannot silently reset rotation or use a stale
footprint. Existing compatibility tests must reflect this deliberate contract change.

The two house controls mean different things: availability can be paused, while
the required contract cannot be downgraded just to make an old client writable.
Allow updated clients to move/store/flip an existing rotated item while availability
is paused; reject new angle changes. Preserve its current rotation.
Retain facing metadata and image files used by saved items. Recovery must not
silently reset their rotations or remove the artwork needed to draw them.

```mermaid
flowchart LR
    Schema["Add fields; rotation stays off"] --> Client["Deploy capable frontend"]
    Client --> Both["Verify both devices/PWAs updated"]
    Both --> Enable["Enable rotation and require contract 2"]
    Enable --> Hold["Can pause new rotations later"]
    Hold --> Retain["Retain saved directions and new write contract"]
```

**A write guard does not make an old renderer understand a rotated picture.**
Both intended clients must update before enabling nonzero rotations. Test the
actual previous client/cache as part of rollout, including a stale page and PWA.
Do not mark this compatibility check passed from source inspection alone.

The new client must handle the pre-migration schema explicitly: angle-zero ordinary
editing can use the verified legacy capability path, while Rotate stays hidden.
Do not fall back to a legacy write because a modern request timed out.

Migration numbering was chosen after integrating latest main `3b70ff7`, which
contains `0020_pet_interactions.sql`. Phase 2 uses `0021_furniture_rotation.sql`.
Released migrations remain unchanged. Recheck numbering before the final PR;
no hosted SQL is applied here.

## 7. Reload and offline behaviour

Save a version 3 house snapshot containing rotation and placement versions.
Read known version 1/2 snapshots by supplying zero rotation/version where those
fields did not exist; retain their existing house/area compatibility rules.

```mermaid
flowchart LR
    Old["Known v1/v2 saved copy"] --> Zero["Read old items at angle zero"]
    New["New v3 saved copy"] --> Preserve["Read saved angles and versions"]
    Zero --> Draw["Draw the saved house read only"]
    Preserve --> Draw
    Draw --> Reconnect["Reconnect and refresh authoritative items"]
```

Missing fields in a recognized legacy snapshot are different from malformed
modern fields. Do not silently change invalid/unsupported modern angles to zero.
Fail visibly, preserve data and require an update/reload instead of drawing one
pose while checking another footprint. Old clients rejecting a v3 offline copy
is a rollout limitation to test and document, not permission to misread it as v2.

Precache every adopted facing sheet. Offline Rotate/Flip/Place/Store remain
disabled. Reconnect re-reads the server; there is no offline rotation write queue.

## 8. Interaction audio architecture

The app already has seven synthesized effects and a per-device Sound Effects
switch. Keep that foundation and improve its lifecycle before adding more
callers. The companion [audio audit](ISSUE_3_AUDIO_AUDIT.md) identifies exact
current call sites and distinguishes source observations from listening results.

```mermaid
flowchart LR
    Local["Player action"] --> When["Accepted preview or confirmed result"]
    When --> Policy["Shared sound rules"]
    Settings["Sound / volume / optional footsteps"] --> Policy
    Policy --> Engine["One existing Web Audio engine"]
    Engine --> Cue["One short cue"]
```

- **Timing:** quiet selection/draft acknowledgements follow valid local actions;
  save/purchase success cues follow confirmed success. Failure keeps visible
  feedback and a gentle rejection cue. No sound per drag frame or letter typed.
- **Ownership:** the initiating action owns its cue. Make the wallet counter
  visual-only after auditing all reward paths. Partner updates, reconnects and
  redraws do not replay local action sounds. One result/reward uses one cue.
- **Engine:** typed interaction names, one AudioContext, master volume, bounded
  voices, priorities, cooldowns and bounded operation-ID deduplication. Support
  existing oscillator recipes and short cached audio buffers for adopted WAV
  candidates; no additional framework or audio service. The whole audition
  library is review-only and must not become a production download.
- **Lifecycle:** muting/backgrounding stops scheduled notes; release ended nodes,
  drop skipped/stale cues and recover on eligible foreground gestures. Muted or
  unavailable audio must not create work or interrupt gameplay/save callbacks.
- **Controls:** retain existing sound preferences; add a bounded per-device
  effects-volume slider and optional footsteps switch (default off). Choose
  actual volume/recipe defaults after review, not by claiming an unheard mix works.
- **Walking:** use actual local movement after collisions, with quiet bounded
  cadence. No steps for blocked movement, teleports, partner interpolation,
  idle/hidden states or scenes where movement is disabled.
- **Coverage:** furniture/edit flow, room transitions, pets, purchases, photo
  interactions, nudges and mini-game actions/results. Audit remaining registered
  games in Phase 1. Preserve existing gameplay and offline write restrictions.
  Revised options include species greetings (variants reuse their base species),
  feeding/hatching and material footstep alternatives. Use one greeting per
  deliberate pet tap; do not stack panel ticks or add autonomous cries. New
  mechanics and automatic floor-material mapping are not implied by samples.

Audio needs no database fields or cross-player sound messages. Procedural cues
ship with cached code; selected sample files must be credited, precached and
decoded once, with offline/missing-file tests. Physical listening checks are separate from fake API and
browser tests. No ambience, background soundtrack, seating or shared TV/piano
playback is included; future #21/#22 can call the same sound boundary.

## 9. Implementation phases and checkpoints

```mermaid
flowchart LR
    P1["1. Art, sound palette and rules"] --> P2["2. Rotation database contract"]
    P2 --> P3["3. Shared audio foundation"]
    P3 --> P4["4. Room rendering and movement"]
    P4 --> P5["5. Controls, sync and gameplay cues"]
    P5 --> P6["6. Regression and listening review"]
    P6 --> P7["7. One PR and release handoff"]
```

| Phase | Work | Milestone / checkpoint | Status |
| --- | --- | --- | --- |
| 1 — Art, sound palette and rules | Audit licensed starter facings and all game modules; show art previews; define pose helpers/tests and approved sound event map/palette | **M1:** Real alternate art, pose tests and sound direction reviewed; exact sound mix/defaults require an authorized audition | Starter art/sound direction accepted; additional scouting requested |
| 2 — Database contract | Add migration, angle allowlist generation, versioned placement RPC, grants/legacy guards and off-by-default rollout controls | **M2:** Existing rows stay unchanged at zero; membership, invalid angles, stale saves and upgrade/concurrency SQL/integration tests pass | Complete locally; review checkpoint |
| 3 — Shared audio foundation | Harden the existing engine; typed event rules, approved oscillator/buffer playback and asset cache, volume/footsteps preferences, lifecycle cleanup, voice limits, priority and duplicate suppression | **M3:** Engine/settings and decoded-output tests pass; mute/background/unavailable or missing audio stay quiet and never break gameplay | Complete locally; Windows WebKit PCM gap recorded |
| 4 — Scene, geometry and movement | Resolve placed/preview poses, selection/hit/drag/depth and walking rules; add optional local-distance footsteps | **M4:** Real views and non-square geometry work; footsteps respect movement, collision, settings and scene cleanup | Complete locally; approved sofa sets only |
| 5 — Controls, persistence and gameplay cues | Rotate/drafts/busy saves, Realtime and v3 snapshots; wire furniture, room, pet, shop, social and game cues with one owner per action | **M5:** Two clients preserve poses; failures/offline recover; cues reflect actual actions/results without reward duplicates or remote echoes | Complete locally; M5 results recorded |
| 6 — Regression and listening acceptance | Full rotation/upgrade/old-client/PWA journeys plus sound lifecycle, outcomes, rapid taps, resource bounds and physical listening checks | **M6:** Automated and visual evidence recorded; actual listening/device outcomes or remaining manual gaps documented honestly | Not started |
| 7 — PR and release handoff | Refresh main/migration number; open one rotation-and-audio PR with `Closes #3`; cross-review/CI and ordered rollout/recovery | **M7:** Reviewer/full local pre-PR gate/release outcomes recorded when they occur; hosted enablement is separately authorized | Not started |

### Phase 1 in more detail

- [x] Inspect current LimeZu/Bitglow/other already-approved source art; do not
  assume two different chairs/colours are facings of the same object.
- [x] Prefer adding views to existing item IDs. Show a contact sheet with names,
  angles, source rectangles and base/turned footprints before adopting them.
- [x] Aim for a non-square real example; square pieces can still demonstrate
  direction changes, but synthetic geometry tests alone do not satisfy real-art acceptance.
- [x] If no suitable free views exist, report the gap at M1. Do not fabricate
  facings with a bitmap rotation or claim a test-only sprite ships the feature.
- [x] Keep broad sourcing/large catalogue expansion in #10. New sources or new
  shop entries require review; retain existing prices, starters and licence notices.
- [x] Introduce pure helpers for supported-angle cycling, resolved footprint,
  native sprite/sheet selection and the rotation-then-flip coordinate convention.
- [x] Prove all existing entries still resolve exactly as before at zero.
- [x] Complete the audio event inventory across all registered mini-games and
  reward paths; identify the single owner for each action/result cue.
- [x] Prepare a small original synthesized palette for preview, save, failure,
  pet, game-result and optional footstep feedback. Ask before an audition process.
- [ ] Review volume, repetition, voice/cooldown limits and settings defaults;
  retain the existing Sound Effects choice and default footsteps off.
- [ ] Agree intentional quiet cases: redraws, remote sync, continuous dragging,
  individual typed letters, blocked walking and stale callbacks.

**M1 review:** real starter faces, metadata/footprint convention, sound event map
and auditioned palette/defaults. Record anything not yet heard as pending.
Only after that checkpoint should database implementation begin.
The candidate defaults/action owners, reproduction commands and actual checks
are recorded in [Phase 1 evidence](ISSUE_3_PHASE_1_FOUNDATION.md). Existing seven
recipes are unchanged; 16 new recipes are review candidates, not wired actions.
The [2026-11-04 revision](ISSUE_3_AUDIO_REVIEW_2.md) supersedes the initial audition
with a larger balanced library; the two sofa art sets are accepted.

### Phase 2 implementation checkpoint

- [x] Integrate latest main before selecting migration 0021; preserve its pet
  interactions, photo saving and existing purr/toss sounds.
- [x] Add zero-default angles/versions and separate availability/required-contract
  controls without replacing existing items or changing the economy.
- [x] Save the complete pose through an explicit versioned RPC; reject stale
  writes and make current-version no-ops harmless.
- [x] Revoke direct pose writes, protect rollout/catalogue policy, retain the
  checked legacy RPC for contract-1 houses and prevent contract downgrade.
- [x] Generate server-facing allowlists from validated native-art metadata while
  keeping pinned older-schema seeds usable. Production entries remain at zero.
- [x] Verify scratch SQL, actual Auth/PostgREST, forced partner/catalogue lock
  contention and a populated upgrade/rollback/replay without resetting poses.
- [x] Complete the frozen baseline and house-area upgrade compatibility reruns.
- [x] Record owned-resource cleanup and the completed M2 checkpoint.

Detailed API, diagrams, results and limitations:
[Phase 2 database evidence](ISSUE_3_PHASE_2_DATABASE.md). M2 is closed; Phase 3
was subsequently authorized.

### Phase 3 implementation checkpoint

- [x] Keep a single context/mixer for legacy oscillators and reviewed WAVs.
- [x] Reproduce a bounded original selection and precache it; exclude the full
  audition library and third-party review packs from production.
- [x] Add device volume/footsteps preferences with safe old-setting migration.
- [x] Stop notes and transient ownership on mute, background, logout, area/house
  changes and actual scene destruction; guard late resumes and callbacks.
- [x] Add bounded voices/cues, priority, cooldowns, operation deduplication,
  cancellation, cache eviction and immediate fallback without delayed replay.
- [x] Implement unit/component/PCM reproduction checks and standalone native
  browser fixtures, with CI wiring.
- [x] Run Chromium/WebKit checks after temporary-process approval, record actual
  capability skips and close the local M3 checkpoint.

[Phase 3 evidence](ISSUE_3_PHASE_3_AUDIO.md) records exact results and limitations.
At the M3 checkpoint Phase 4 had not started; it was subsequently authorized.
Approved temporary audio services were stopped; the
interactive app preview and Docker remained off throughout Phase 3.

## 10. Verification matrix

| Area | Important cases |
| --- | --- |
| Pure pose rules | Four turns return to base; partial facing sets skip missing angles; 2x1 becomes 1x2; flip order; unknown/invalid poses fail visibly |
| Geometry | Rotated candidate and existing obstacles; wall/floor/rug layers; room edges; avatar space; connected paths; unchanged top-left anchor |
| Rendering | Same item changes frame even when its key is unchanged; sheet changes; native image bounds; tall/wide objects; selection, depth and hit testing; cleanup |
| Edit UI | Eligible/ineligible items; Selected/Placing chip; draft Rotate/Flip; Cancel; busy actions; failed save and scope-change recovery |
| SQL and access | Zero backfill, enum/allowlist, member/outsider and cross-house checks, generated seed consistency, version increment/CAS, legacy/direct-write rejection, paused availability |
| Concurrency | Rotate vs move/store/flip; two partners rotating; old response after newer Realtime; timeout reconciliation without an extra turn |
| Realtime and persistence | New fields reach partner; store/re-place; room changes; reload; stale reads/responses never reset a newer pose |
| Offline and rollout | v1/v2 reads, v3 roundtrip, malformed modern data, cached facing sheets, disabled writes, reconnect, previous PWA/client and schema capability paths |
| Phone acceptance | Touch targets, safe areas, Selected/Placing controls, edge rotation, portrait/landscape; physical iPhones recorded separately from WebKit |
| Core independence | Rotate/place/sync still work when the FastAPI extras server is unavailable |
| Audio engine/settings | Legacy preference defaults, mute cancels active/scheduled notes, volume limits, unsupported/throwing APIs, gesture recovery, hidden state, voice bounds, cooldown/dedupe expiry and node cleanup |
| Audio callers | Valid local actions only; preview versus saved success; correct game outcomes/actual rewards; one cue per action, no Realtime/reload echoes, no stale sounds after scope changes |
| Decoded audio / assets | Nonzero unclipped PCM; distinct textures; approved provenance/size; missing/undecodable sample fallback; cached offline playback; species variants reuse base sounds |
| Footsteps | Actual local distance; blocked keys, idle, teleport and scene/menu/edit changes; opt-out; no remote/pet interpolation sound |
| Listening acceptance | Soft balanced mix, overlap/fatigue, actual iPhone/PWA/headphones/system-volume and interruption recovery; mocked/automated WebKit is not physical listening proof |

Run relevant frontend tests, lint, typecheck, catalogue checks and production build.
Run scratch SQL plus real authenticated/upgrade/concurrency integration tests for
the database change. Use sequential Chromium/WebKit jobs for changed journeys.
Ask before their servers/containers/browsers, and stop only owned resources after
the run. Record exact results; a planned or unperformed check is not a pass.

## 11. Expected files and boundaries

| Location | Responsibility |
| --- | --- |
| `frontend/src/game/catalog.ts` and a small `itemPose.ts` helper | Facings, supported rotations and shared pose math |
| `frontend/src/game/entities/FurnitureLayer.ts`, `scenes/RoomScene.ts`, `placement.ts` | Rendering, previews, hit/drag/depth and geometry consumers |
| `frontend/src/features/decorate/` | Rotate controls, draft/busy state and the existing name chip |
| `frontend/src/data/items.ts`, `realtime.ts`, `offline.ts`, house capability types | Atomic pose saves, concurrency, normalization and snapshots |
| `frontend/scripts/generate-catalog-sql.ts`, generated `seed_catalog.sql` | Server angle allowlist from the catalogue |
| A new `backend/supabase/migrations/` file and SQL/integration tests | Schema, secure RPCs, versions, grants and compatibility controls |
| Existing art recipe/exporter and processed sheets, only as needed | Verified starter facings and reproducible pixels |
| `frontend/src/lib/sound.ts`, `settings.ts`, optional small typed interaction helper | Shared synthesized engine, lifecycle/budget/ownership rules and backward-compatible per-device preferences |
| Settings, room/edit/pet/shop/quest/game components; `ui/CoinCounter.tsx` | Controls and correctly timed action cues; remove duplicate global reward chimes after coverage audit |
| Frontend unit/component/renderer/e2e tests | Regression and user-flow evidence |
| `docs/GUIDE.md`, `docs/ASSETS.md`, `PROJECT_SPEC.md`, `CLAUDE.md` | Accurate player rules, provenance and current checkpoint |
| This file and `docs/ISSUE_3_AUDIO_AUDIT.md` | Decisions, audio inventory, phase status, milestones, checks and remaining work |

No framework change, FastAPI requirement, new currency, global undo history,
auto-rearranging furniture or broad server collision-engine rewrite is proposed.
Rotation art expansion is #10; sitting/sleeping is #21; shared object states are
#22. Their data can build on the saved pose and documented transform convention.
Rendering API reference for implementation: [Phaser 3.90 Image](https://docs.phaser.io/api-documentation/3.90.0/class/gameobjects-image).

## 12. Final acceptance and result tracker

- [ ] A real catalogue item rotates using approved alternate art; unsupported items do not.
- [ ] Turned footprints, drawing, ghost, selection and walking agree.
- [ ] Flip remains independent; bounds/collisions/path checks retain their rules.
- [ ] Rotation costs nothing and preserves item IDs, inventory and house rules.
- [ ] Saving, conflicts, failure recovery, partner sync and reload are verified.
- [ ] Store/re-place and legacy/new offline snapshots preserve the intended pose.
- [ ] Migration/grants/RPC and old-client rollout/recovery checks pass.
- [ ] Required unit, SQL, integration and browser results are recorded.
- [ ] Visual examples and actual physical-device outcomes/limitations are recorded.
- [ ] Reviewed interaction sounds cover agreed actions and accurately reflect saved results/rewards.
- [ ] One cue per logical action; no reward duplication, remote echoes, redraw sounds or delayed backlog.
- [ ] Sound/volume/footsteps preferences persist safely; mute stops notes and footsteps default off.
- [ ] Audio remains bounded, cleans up on exit and fails silently without disrupting gameplay.
- [ ] Actual listening and iPhone/background/headphone outcomes are recorded separately from automated API tests.
- [ ] Other developer review and the required full local pre-PR gate pass on the actual PR head (upstream main disables hosted CI).
- [ ] Hosted SQL, feature enablement and post-release smoke results are recorded separately when authorized.

| Result | Current evidence |
| --- | --- |
| Starting point | Clean branch from main `3507f11`; issue #2 merged in PR #49 |
| Design | Revised rotation/audio design approved by the user on 2026-11-03 |
| Real rotatable artwork | Two four-view Bitglow sofas registered in Phase 4; six nonzero views in a separate reproducible atlas. Other scouted art remains unregistered |
| Audio audit | Existing seven-effect engine/call sites inspected; gaps and potential duplicate-reward paths documented, not audibly reproduced |
| Sound palette / device listening | 35 adopted original WAVs with preserved oscillator fallbacks; 90 audition choices remain outside production. Phase 5 wires typed local gameplay owners; actual physical listening remains Phase 6 |
| Runtime/schema changes | Migration 0021 supplies the saved-pose contract. Phase 3 adds the shared audio engine/controls. Phase 4 registers two native view sets, resolves drawing/geometry and produces optional local-distance footsteps. Phase 5 supplies Rotate/draft controls, versioned client saves, monotonic sync/v3 snapshots and semantic gameplay callers |
| Tests and services | Phase 5: 857 frontend tests / 90 files, 13 backend fixture cases, static/generated/build checks and five browser journeys per engine pass; native offline screenshots inspected and owned resources stopped. [M5 evidence](ISSUE_3_PHASE_5_CONTROLS.md). Historical Phase 4: 797 frontend tests / 86 files plus final focused geometry checks, nine exporter cases, 21 migrations / 16 SQL suites, static/build checks and seven browser cases per engine pass. Owned resources stopped; [Phase 4 evidence](ISSUE_3_PHASE_4_SCENE.md) includes screenshots. Prior audio measurements / Windows WebKit PCM gap remain in [Phase 3 evidence](ISSUE_3_PHASE_3_AUDIO.md) |
| PR / hosted changes | None for #3 |

## 13. Change log

| Date | Phase | Change and evidence | Next checkpoint |
| --- | --- | --- | --- |
| 2026-11-03 | Planning | Read issue #3, contribution rules, catalogue/sheet support, geometry, scene/ghost/edit controls, placement RPC/grants, Realtime and offline format. Wrote the proposed architecture, six phases, diagrams and verification matrix. | Review the plan, then authorize plan commit/push and Phase 1 |
| 2026-11-03 | Scope/design revision | User added interaction audio on this branch. Audited current synthesized effects/settings/call sites/tests; added the audio design, proposed controls, ownership/lifecycle fixes and seven revised phases. No runtime changes or playback. | Review the revised plan and audio scope, then authorize commit/push and Phase 1 |
| 2026-11-03 | Approval | User approved the revised design, plan commit/push and beginning Phase 1. | Commit/push this plan, then implement Phase 1; ask before audition/test services |
| 2026-11-03 | Phase 1 foundation | Plan pushed as `7d11889`. Added pose types/helpers and 26 tests, verified two real four-view sofas, preserved seven existing recipes and prepared 16 new candidates/27 cue definitions. Full frontend checks pass; local HTML preview opened with explicit permission. [Evidence](ISSUE_3_PHASE_1_FOUNDATION.md). | User M1 review of sofa views, palette and candidate defaults; Phase 2 not started |
| 2026-11-04 | Phase 1 review revision | User accepted sofa artwork, requested all-furniture clarification and reported quiet sounds. Added 69 balanced WAV choices, species/footstep/interaction options and decoded-output/playback checks using explicitly authorized muted Chromium. [Revision evidence](ISSUE_3_AUDIO_REVIEW_2.md). No production sound wiring or Phase 2. | User sound selection/listening review |
| 2026-11-04 | Approval / additional scouting | User praised revised sounds and authorized commit/push; foundation pushed as `ac64a6d`. Scouted 11 more native item sets, audited 150 placeables and added 17 Kenney / four pat-play sound candidates. [Scouting evidence](ISSUE_3_SCOUTING.md). | Review additional finds; integrate latest main before Phase 2 when requested |
| 2026-11-04 | Phase 2 / M2 | User authorized the next phase and sequential temporary database tests. Merged main `3b70ff7` as `28d3246`, implemented migration 0021 and validated generated allowlists/full-pose RPCs/grants/locks/upgrade/replay. Corrected a direct-insert HTTP permission status; all affected cases pass. [Database evidence](ISSUE_3_PHASE_2_DATABASE.md) records exact results and verified container/engine cleanup. | Review Phase 2; Phase 3 is the shared audio foundation. No hosted enablement or Phase 3 work |
| 2026-11-04 | Phase 3 implementation | User authorized the next phase after local M2 commit `97e4ec9`. Added shared audio lifecycle/policy/cache, 35 original WAVs, safe device controls, regression tests and CI/native fixtures. [Audio evidence](ISSUE_3_PHASE_3_AUDIO.md) distinguishes completed checks from pending browser verification. No services started. | Await native-browser resource approval, finish M3, then review before Phase 4 |
| 2026-11-04 | Phase 3 / M3 verification | User approved sequential temporary audio checks. 786 frontend tests / 84 files, static/generated/build checks and Chromium's six cases pass. Windows WebKit has no standard/legacy Web Audio APIs: two capability/settings cases pass and four native PCM cases are explicitly skipped. Result JSON and cleanup recorded; no speaker output or app/database preview. | Review local M3; Phase 4 is artwork/geometry and local-distance footsteps. Native WebKit CI/physical listening remain later acceptance |
| 2026-11-04 | Phase 4 / M4 | User authorized Phase 4 and pushing current work; branch pushed through `63d1bfd`. Added separate six-view atlas, two supported sofa templates, shared scene/geometry consumers and optional local-distance footsteps. Fixed fragmented routes, hidden drag restoration on view refresh and repeated scene disposal. [Evidence](ISSUE_3_PHASE_4_SCENE.md): 797 frontend cases, nine exporter cases, all SQL suites and seven native cases per browser pass. Services stopped and screenshots inspected. | Review local M4; Phase 5 is Rotate/drafts, modern saves/sync/offline snapshots and semantic gameplay callers |

For every implementation phase, append changed files/commit, actual test results,
resource cleanup, unresolved decisions and the next checkpoint. Keep review,
merge and hosted release outcomes separate from local implementation results.

## Phase 4 implementation checkpoint (2026-11-04)

The user authorized Phase 4 and pushing existing work. Pushed the same branch
through `63d1bfd`, including the main merge and M2/M3 commits. Added a separate
reproducible facing atlas for the six approved nonzero sofa views; the existing
113-frame atlas remains byte-identical. Rendering/geometry now resolve item
directions; local-distance footsteps and scene regression checks are complete.
The user approved one scratch Postgres container followed by one standalone Vite
server and sequential Chromium/WebKit checks. No Supabase/backend or interactive
app preview is authorized by that approval. Phase 5 remains separate.

- [x] Register approved native facings without changing base artwork, IDs or prices.
- [x] Resolve placed/ghost pictures, selection, picking, depth and drag anchors.
- [x] Resolve both candidates and blockers in avatar/pet geometry and walking.
- [x] Produce optional local-distance footsteps with quiet/reset/lifecycle gates.
- [x] Verify source reproduction, SQL, native pictures/movement and cleanup.

[Phase 4 results and screenshots](ISSUE_3_PHASE_4_SCENE.md) close M4 locally.

## 2026-11-04 approval and scouting extension

The user praised the revised sounds, authorized committing/pushing all current
changes, and requested scouting for more rotation/flip artwork and sounds for
additional actions. The existing sofa set and sound direction are accepted.
This scouting request did not itself authorize Phase 2. The user's subsequent
“move onto the next phase” instruction authorized Phase 2; temporary sequential
database tests were separately approved. New finds remain review candidates
until adopted into the renderer/catalogue in later phases.


## Phase 5 implementation checkpoint (2026-11-04)

The user authorized Phase 5 and temporary sequential verification services. All
changes remain on `feature/3-furniture-rotation`; Phase 4 was pushed as `5e6cadf`.

- [x] Add eligible Rotate controls, top-left validation, full-pose placement drafts
  and per-item busy/offline controls; retain name chip, Flip/Store/Done.
- [x] Save absolute poses through v2 with expected versions; guard stale drafts,
  drags, reads, Realtime, room responses, view/account changes and uncertain saves.
- [x] Keep explicit pre-0021 compatibility separate from malformed modern data;
  preserve sticky contracts and paused existing angles.
- [x] Write/validate v3 copies; normalize known old copies; prove native cached
  artwork/audio and read-only offline reloads without mutation requests.
- [x] Assign local action sound owners and audit quest/game award paths; remove
  wallet-driven sound and avoid remote/reload/late-callback echoes.
- [x] Verify 857 frontend tests, 13 fixture backend tests, static/generated/build
  checks and five real browser journeys per engine; inspect offline screenshots.
- [x] Stop owned services/stacks and the Docker Desktop instance started for them.

[Phase 5 evidence](ISSUE_3_PHASE_5_CONTROLS.md) records exact results, fixes,
screenshots and remaining limitations. No hosted migration/activation or
interactive preview was performed. Stop before Phase 6's full regression and
physical listening acceptance. Fetch found main `8890368` with the new full
local pre-PR gate and disabled hosted CI; integrate it during acceptance/handoff,
then record the gate on the eventual single PR head. No CI pass is invented.


## Phase 6 acceptance checkpoint (2026-11-04)

The user requested pushing Phase 5, continuing acceptance and a PR at the final
technical checkpoint. Phase 5 `0262334` is pushed; main `8890368` was merged
cleanly as `8a0f565`. The approved full service matrix runs sequentially with
no interactive preview. [Phase 6 acceptance](ISSUE_3_PHASE_6_ACCEPTANCE.md)
describes the portable gate, exact-head receipts, committed-save/lost-ack
regression and physical-device checklist. The PR description records actual gate
results on its head, not hypothetical hosted checks. Phase 7 is the review/release
handoff on this same branch; it does not imply merge or hosted activation.
