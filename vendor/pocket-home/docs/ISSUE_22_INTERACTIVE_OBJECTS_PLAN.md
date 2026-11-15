# Issue #22: make the house's objects work

[GitHub issue #22](https://github.com/suryaansh2002/pocket-home/issues/22)

## Current checkpoint

- **Phase 4 approved/pushed `f46ed4d`; Phase 5 approved/pushed `84a0c52`; Phase 6 handoff and full acceptance prepared.** Phase 2 is committed/pushed as `294f3bd`; Phase 1 as `e7d9c74`. See [Phase 3 implementation/evidence](ISSUE_22_PHASE_3_LIGHTS.md) and [screenshot gallery](issue-22/phase-3/index.html). See [Phase 4 media and local listening](ISSUE_22_PHASE_4_MEDIA.md). See [Phase 5 lifecycle checks and fixes](ISSUE_22_PHASE_5_LIFECYCLE.md). See [Phase 6 handoff](ISSUE_22_PHASE_6_HANDOFF.md). Exact receipt/final handoff determines automated acceptance; physical device and PR/release approval remain separate.
- Branch: `feature/22-shared-object-interactions`, from updated main `aa6e303` on 13 November 2026. Keep all phases on this branch, with one eventual PR.
- Phase 1 art/audio and Phase 2 foundation are approved. The authorised Phase 3 now adds live light controls and rendering; no hosted migration has been applied. Temporary targeted verification is complete and all owned services are stopped.
- At each phase, record changes, commit, actual evidence, outstanding decisions and next checkpoint. Pause for the user's next-phase instruction unless they authorise several phases together.
- Ask before browsers, servers, Docker or interactive previews. Verification stays sequential, unit workers capped at two, and owned resources stopped afterward. Preserve passed receipts; run remaining work and checks affected by later changes, without repeating suites without a reason. No paid tools/assets, hosted workflows or live-data changes.

## 1. The idea in simple terms

Furniture already lets us sit and sleep. This issue makes objects usable too:

```mermaid
flowchart LR
  Tap[Tap a lamp] --> Save[Save ON in the house]
  Save --> Mine[My lamp glows]
  Save --> Partner[Partner's lamp glows]
  Save --> Reload[Still ON after reopening]
  Save --> Offline[Last confirmed state in saved copy]
```

**Shared object state; local listening.** When you switch on a record player, your partner sees its animation. Their phone stays silent until they choose **Listen here**. Reopening either phone never starts music automatically.

## 2. Scope

| Object | Shared and saved | Visible result | Sound proposal |
|---|---|---|---|
| All six existing lamps | On/off | Colour/shape-matched local glow | Optional switch cue on the acting phone |
| Brick fireplace | On/off | Flame loop and warm glow | Ignite cue; no continuous crackling initially |
| New TV | On/off and selected channel | Three calm pixel channels: aquarium, cosy scenery, fictional programme | No programme audio |
| New record player | On/off and selected track | Record/spindle animation | Three small licensed/original loops: calm, playful, evening; explicit local listening |
| New piano | No saved note state | Brief key/note feedback | Short local notes; no multiplayer music stream |

**Approved scope expansion (13 November 2026):**

1. **Consistent lighting:** Cream lamp, Blue lamp, Dining tripod lamp, Cream reading lamp, Compact reading lamp and Wide-shade floor lamp, each with reviewed glow colour, shape and anchors.
2. **Gentle switching:** bounded lamp illumination, TV wake-up and player start/stop effects; immediate reduced-motion alternatives.
3. **Discoverable interactions:** subtle nearby/selected-object indicators and labelled accessible actions, without permanent sparkles.
4. **Clear local listening:** distinguish shared ON from listening on this phone; explicit Listen here and Stop listening.
5. **TV choices:** three free/original pixel loops, with a shared, saved channel per TV. No streaming or programme audio.
6. **Music choices:** three small free/original loops, with a shared, saved track per player. Sound remains local and opt-in.

All six are part of this issue, not optional later features. Asset candidates, exact visuals, wording and prices still go through Phase 1 review.

Include play-mode taps, accessible labelled controls, partner Realtime, reload, read-only offline state, reduced motion, supported native furniture views/flips, both character families nearby, and free/original art/audio with provenance. Propose prices for the three new objects during Phase 1 using current economy bands; review exact values before catalogue implementation. Existing prices/earning rules stay unchanged.

Keep separate: whole-house day/night lighting, sleep mode, together rewards (#23); pets/mini-games hooks (#24); genuine new character performance poses (#81); multiplayer music, composition/streaming, appliance interactions, fuel/bills; general rotation art (#10/#108/#109); Edit layout redesign (#107), garden and additional properties.

Object use does not require walking to a switch or a new character pose. A valid lamp tap should not evict somebody from a sofa, block movement or interrupt a pet's simulation. Piano feedback is on the object, without claiming a seated piano-playing avatar animation.

## 3. Existing foundations and concrete gaps

Audited on main `aa6e303`:

| Existing code | Reuse / required change |
|---|---|
| `frontend/src/game/catalog.ts` | Extend the `launch` / `sit` / `sleep` union with explicit `toggle` and `play` metadata and per-view effects. |
| `frontend/src/game/scenes/RoomScene.ts` | Preserve play/Edit split and pet-throw precedence. It currently routes every non-launch interaction to sit/sleep; replace that assumption with explicit routing. |
| `frontend/src/features/room/useFurnitureActions.tsx` | Reuse accessible chooser/focus patterns, including dispatch after a sheet closes. Preserve immediate Cancel/Stand up. |
| `frontend/src/data/items.ts` | Equal `placement_version` Realtime rows are currently ignored. Independent power changes need a new merge rule. Fetches, placement responses and optimistic rollback must also preserve newer power state. |
| `backend/supabase/migrations/0021_furniture_rotation.sql` | Reuse secure placement functions, managed revisions and house-then-item lock order; no direct client power updates. |
| `frontend/src/data/offline.ts` | Current writer is v4 for styled houses, v3 for older servers, with v1-v4 readers. Extend the actual current contract. |
| `frontend/src/lib/sound.ts`, `audioEngine.ts`, `settings.ts` | Reuse the single engine, gesture unlocking, bounded effects, sound toggle and 30% default volume. The engine needs an explicit bounded object-loop API. |
| Item pose/view and art preparation code | Resolve native supported drawings and flips. Do not quarter-turn a front-facing TV to invent side artwork. |

Core object use works directly with Supabase, without FastAPI.

## 4. Proposed architecture

```mermaid
flowchart TD
  Input[Canvas tap or accessible button] --> Router[Route exact action type]
  Router --> Rest[Existing sit and sleep]
  Router --> Games[Existing game launch]
  Router --> Power[Object power or media request]
  Router --> Notes[Local piano action]
  Power --> RPC[Authenticated database function]
  RPC --> Items[Confirmed items store]
  RPC --> RT[Existing items Realtime channel]
  RT --> Partner[Partner's items store]
  Items --> Visual[Object effects layer]
  Items --> Cache[Confirmed offline copy]
  Items --> Audio[Local object audio controller]
  Gesture[Listening gesture and sound preferences] --> Audio
  Notes --> Audio
```

Keep five small responsibilities: catalogue rules; safe data writes; an effects layer; local audio control through the existing engine; React controls for labels, state, focus and touch. Phaser handles world hit-testing/rendering, without a second competing menu system.

```mermaid
flowchart LR
  subgraph Shared[Saved for both partners]
    Placement[Identity and placement]
    Power[Power, channel or track, state revision]
  end
  subgraph Local[Temporary on this phone]
    Listen[Listening to this player]
    Preferences[Sound setting and volume]
    Handles[Notes and audio handles]
  end
  Power --> Visible[Visible ON state]
  Power --> Offered[Listening can be offered]
  Listen --> Audible[Music can be heard]
  Preferences --> Audible
```

Never persist listening consent, audio handles, animation frames or piano-note history. Power uses database Realtime, not temporary seat leases or high-frequency Presence writes.

## 5. Data safety and simultaneous actions

Propose additive `items.is_on` (boolean, false by default), a nullable validated `items.media_key` for TV/player selection, and managed non-negative `items.state_version`, independent of `placement_version`. Power and media selection form one versioned state group. Lamps/fireplace/piano have no selectable media. For TV/player, a null key means the documented catalogue default; an explicit selection must be one of that item's allowed stable keys.

Add server catalogue power/media capabilities and allowed option keys synchronised from the catalogue rules, plus an explicit house object-contract version. Do not trust client item types, arbitrary URLs, asset paths or prices; do not overload the rotation contract. Define defaults and keys in one source used by server validation and rendering.

Proposed function shape; final naming belongs to implementation review:

```text
set_item_state(house_id, item_id, desired_on, desired_media_key,
               expected_state_version, expected_placement_version)
    -> canonical item row
```

Check authentication, membership, item ownership, supported placed object, allowed media key and both revisions. Follow house-then-item lock order and fixed search path. Deny direct authenticated/anonymous writes to new fields and managed revisions; test grants and RLS as well as the function. No wallet, membership, price or placement changes through this function.

Request an explicit desired state, not **invert** or **next track**. One pending request per item. On timeout, read back; do not blindly retry. Reject stale revisions even if the desired value matches. A same-state request with current revisions is a no-op without another event. Changing a selection while OFF keeps the object OFF; power changes preserve its selection. Concurrent channel/track/power edits use the same state revision and surface conflicts. No new receipt/coin ledger is needed.

```mermaid
sequenceDiagram
  participant A as You
  participant DB as Database
  participant B as Partner
  A->>DB: Set ON, state revision 3
  B->>DB: Set ON, state revision 3
  DB-->>A: ON, state revision 4
  DB-->>B: Conflict, refresh saved state
  DB-->>A: Realtime ON, revision 4
  DB-->>B: Realtime ON, revision 4
```

**Moving and switching must not undo each other.** Merge placement fields by `placement_version` and the power/media tuple by `state_version`. Apply that rule to Realtime, reads, both RPC replies and optimistic placement rollback. Object state changes must not reset a newer move or invalidate a valid seat lease. Missing/malformed modern state is not silently treated as legacy OFF or an invented selection.

| Event | Shared policy proposal | Local cleanup |
|---|---|---|
| Move/flip/rotate within an area | Keep power; increment placement revision | Re-anchor effects; cancel listening requests tied to the old placement |
| Store or transfer to another area | Reset OFF atomically in placement write; retain valid channel/track selection | Stop loop/effects; re-placing starts OFF |
| Sell stored object | Existing atomic sell removes item | Release remaining handles |
| Leave room/account, hide tab, disconnect, mute or zero volume | Do not turn the shared object off just because one viewer leaves | Stop local loop/intent; fresh listening gesture required afterward |

Cover current and legacy placement functions. Storage/transfer resets cannot depend on a second client request. Keep older clients from erasing new state or gaining direct-write access.

## 6. Controls and visual/sound review

**Control proposal for review:** generalise **Relax** to **Interact**, with Rest and Objects sections. Also provide an object-list entry inside the existing Rooms sheet so it remains reachable while the dock offers immediate **Stand up / Cancel**. Reuse the five dock slots; coordinate this small integration with #107 without taking over its layout work. Tapping an object is a shortcut to the same actions.

```text
Interact                         Objects in Living room
+----------------------------+   +----------------------------+
| Rest                       |   | Cream lamp        OFF      |
|   Sit - Little sofa        |   | [ Turn on ]                |
|   Sleep - Double bed       |   |                            |
| Objects                    |   | Record player      ON      |
|   Cream lamp          OFF  |   | [ Turn off ][Listen here]  |
|   Record player        ON  |   |                            |
|   Piano                    |   | Piano                      |
+----------------------------+   | [ Play a note ]            |
                                 +----------------------------+

TV:            ON     Channel: [Aquarium v]     [Turn off]
Record player: ON     Track:   [Evening v]      [Listen here]
This phone:    Listening to Evening             [Stop listening]
```

Show confirmed state, pending progress and short unavailable/conflict reasons. No success cue before confirmation. Keep 44px targets, keyboard/focus restoration, small-phone/landscape fit and stable canvas geometry. Queued sheet actions belong to the account, house, area and view visit that created them.

Art review covers every supported object view/flip, each of the three channels, foreground/depth, room edges, multiple lights and all current characters seated/sleeping/standing nearby in both styles. Review all three music loops for audibility and distinctness. Effects are character-independent: no new character atlas is required. Missing native furniture directions stay unsupported with reasons and belong to the rotation issues.

Hints belong only to a nearby or selected eligible object, remain readable with reduced motion, and disappear on view change/Edit/teardown. They must not consume floor/pet taps, obscure poses or allocate a new perpetual emitter per object.

| Effect | Candidate | Reduced motion |
|---|---|---|
| Lamp | Brief illumination change, steady glow | Immediate steady glow |
| Fireplace | Modest flame loop, fixed warm glow | Static lit flame/glow |
| TV | Calm screen frames; no strobe | Static lit screen |
| Record player | Subtle record/spindle motion | Static ON marker |
| Piano | Brief key highlight/note marker | Static feedback |

**Audio rules:**

- Local **Turn on and listen** may capture a gesture-scoped intent before saving. Start only after confirmation while that exact intent/view is valid. If unlocking/decoding is not ready, show **Listen here**, without delayed surprise playback.
- Partner events, reload, reconnect, unrelated clicks and unmuting never create listening intent. **Listen here** does not write shared state.
- At most one local object loop through the existing context/mixer/cache. Listening to a second player replaces local listening without turning the first shared object off. Provide **Stop listening**. A confirmed track change may update a phone already deliberately listening to that same player, with bounded fade-out/fade-in; it never activates another phone. Guard asynchronous decode by both view/listening intent and the selected state revision so an obsolete track cannot start later.
- Bound short piano notes and effect sources. Stop sources/listeners on all lifecycle exits. Use the existing sound toggle/default volume; motion preferences do not mute sound.
- Prepare three small licensed/original music loops plus a compact piano-note set; measure individual and total file/precache size. Review audibility, distinctness and loudness before integration. No streaming dependencies or unbounded decode cache.

## 7. Phases and milestones

```mermaid
flowchart LR
  P1[1. Look and behaviour proof] --> A[Review A]
  A --> P2[2. Safe shared data]
  P2 --> P3[3. Existing lights]
  P3 --> B[Review B]
  B --> P4[4. TV, music and piano]
  P4 --> C[Review C]
  C --> P5[5. Interruptions and phone polish]
  P5 --> P6[6. Final checks and one PR]
```

| Phase | Work | Milestone / proof | Status |
|---|---|---|---|
| **1. Audit and proof** | All six lamps, off/on/switch/hint storyboards, three channel and three track candidates, licence/size budgets, exact prices and controls sketch. | **M1 / Review A:** [proof approved](ISSUE_22_PHASE_1_REVIEW.md), 10 objects/20 views/eight characters, three channels/music loops, ten distinct offline behavioural checks. Native renderer/browser checks remain separate. | Complete; user approved |
| **2. Shared data** | Migration 0027, allowed keys/defaults, guarded setter, independent placement/state merge, legacy placement compatibility and v5 snapshots. Main `c28a7f7` integrated before testing. | **M2:** [targeted client/SQL, fresh/upgrade/replay/concurrency checks pass](ISSUE_22_PHASE_2_FOUNDATION.md); real JWT/API/renderer/browser acceptance remains later. One scratch container at a time, all stopped. | Complete; user approved |
| **3. Existing lights** | All six lamps/fireplace, gentle transitions, discoverability hints, explicit routing, accessible state controls and partner state. Preserve seats, movement, pet throw and Edit. | **M3 / Review B:** two-player switching, reload, supported views, offline display and actual phone-sized screenshots; [eight native browser passes and gallery](ISSUE_22_PHASE_3_LIGHTS.md). | Complete; user approved |
| **4. New objects and audio** | TV/player/piano, art/catalogue/SQL sync, approved prices, three shared channels/tracks, explicit listening/status/Stop listening, bounded audio and piano feedback; provenance. | **M4 / Review C:** every channel/track reviewed, selections persist/sync, silent partner stays silent, no autoplay/duplicate loops; preferences verified; [implementation/evidence](ISSUE_22_PHASE_4_MEDIA.md). | Complete; user approved |
| **5. Lifecycle and phone polish** | Simultaneous move/power/channel/track/store/sell, late replies/decodes, room/account changes, offline/reconnect, reduced motion, PWA size and repeated cleanup. | **M5:** Chromium/WebKit results, resource measurements and previews. Physical iPhone/PWA acceptance separately recorded; [scope/evidence](ISSUE_22_PHASE_5_LIFECYCLE.md). | Complete; user approved |
| **6. Delivery** | GUIDE/SPEC/ASSETS/TESTING/release notes, current-main diff review, remaining full local pre-PR gate, deployment/recovery notes. Push and one PR when authorised. | **M6:** exact-commit receipts, screenshots/gallery, explicit limitations; [handoff](ISSUE_22_PHASE_6_HANDOFF.md), draft PR when authorised if device acceptance remains. | Prepared; acceptance determined by full local receipt |

For each phase record commit, actual checks/proof links, services stopped, visual approval and unfinished work. Code existing or a gallery opening does not by itself complete a milestone.

## 8. Verification plan

| Layer | Regressions to cover |
|---|---|
| Unit | Action routing, default-denied capabilities, all glow/hint anchors, allowed channel/track keys/defaults, independent revision merges, malformed/legacy boundaries, stale decode/listening cancellation and audio bounds. |
| SQL/security | Outsider/anonymous/other-house access, stored/sold/unsupported items, invalid/cross-object media keys, direct grants/writes, stale revisions, no-op/overflow, atomic storage/transfer OFF with selection retained, legacy placement and unchanged wallet. |
| Integration | Fresh and populated upgrade, competing players, power versus move/store/transfer/sell, canonical reads/reload, replay and transactional migration failure. |
| Component | Labels/state, disabled reasons, pending/repeated presses, sheet removal before dispatch, focus, permanent access to Stand up and the object list. |
| Browser | Two accounts see power/selected media; reload; selections while OFF; simultaneous selection/power conflicts; ephemeral piano; local listening labels/Stop; active versus silent partner track changes; mute/volume/hidden tab/room exit; late replies/decodes; hints/touch/keyboard/Edit/pet throw/seats/walking. |
| Offline/PWA | Older copies, valid/invalid modern state, confirmed-only writer, no queued mutations/playback, small available assets. |
| Resources/visuals | All supported views/flips, both character families, mixed lights, reduced motion; bounded textures/effects/sources/listeners/timers across repeated navigation. |

**Snapshot proposal:** v5 writer for confirmed modern power/media state, retaining v1-v4 readers. Older snapshots have unknown power/selection and no writable object capability, rather than invented confirmed OFF. Servers without the new contract retain the existing compatible writer and explain unavailable object actions. Invalid modern data or unsupported media keys cannot replace a good cache. Confirm the minimal shape in Phase 2.

Keep known Windows WebKit WebGL screenshot limitations separate from functional results and physical iPhone acceptance. Do not claim device performance from desktop measurements.

## 9. Final acceptance checklist

- [ ] Full approved scope has reviewed controls, art, sound and exact new-object prices.
- [ ] All six lamps/fireplace/TV/player have shared persistent power; piano has short local notes.
- [ ] Three TV channels and three player tracks are shared/saved, validated and visible offline; selections while OFF do not turn objects on.
- [ ] Gentle transitions and subtle hints work with reduced motion; listening/Stop labels distinguish this phone from shared power.
- [ ] Both partners, reload and offline agree without placement regressions.
- [ ] No autoplay, blocked movement, accidental seat exit, cross-room stale action or unbounded resources.
- [ ] Sound settings, reduced motion, phone targets and safe areas work.
- [ ] Free/original sources and reproducible preparation recorded; catalogue/server capabilities agree.
- [ ] Required remaining checks pass on the reviewed commit, with real previews and explicit device limitations.
- [ ] Owned services stopped; no development-time hosted migration applied.
- [ ] One branch/PR, deployment/catalogue updates and recovery documented for review.

## 10. Coordination and progress

#21 is merged on main but still open in GitHub: reuse it, retain its device-review caveat and do not rebuild poses. Coordinate controls with #107 and native views with #10/#108/#109. #23 can later consume power for mood, and #24 can reuse routing; neither gains rewards or pet behaviours here.

All six additions are approved for scope. Review A settles their detailed artwork, hint/control wording, local-only piano sound, all channel/music candidates, asset budgets and exact prices. No paid plugin/tool is necessary. Larger suggestions and app-wide audits are mapped to their own issues in the [backlog register](FEATURE_BACKLOG_2026-11-13.md), outside this branch's runtime scope.

| Date | Checkpoint | Result | Next |
|---|---|---|---|
| 2026-11-13 | Branch/design | Recovered interrupted Git index update; verified index/worktree against fetched main before fast-forwarding. Branch at `aa6e303`. Audited source and all 15 open issues; created plan and [inventory](OPEN_ISSUES_2026-11-13.md). No implementation/tests/services. | Review design, then authorise Phase 1. |
| 2026-11-13 | Approved scope expansion | User included all six small additions. Updated #22 and this six-phase plan, including saved channels/tracks and no-autoplay rules. Updated matching backlog issues and created missing ones assigned to Aishwarya; see register. No implementation/services. | Review detailed Phase 1 candidates when implementation is authorised. |
| 2026-11-13 | Phase 1 implementation | User authorised implementation/results, prioritising resource efficiency. Built self-contained art/audio/controls proof from existing sprites and original recipes; input/output hashes and targeted offline checks pass. No server/browser/Docker/production change. See [review notes](ISSUE_22_PHASE_1_REVIEW.md). | Review A: user verifies art, motion, sound and proposed prices before Phase 2. |
| 2026-11-13 | Phase 2 | Phase 1 approved/pushed `e7d9c74`; main integrated as `68a6594`. User approved one temporary Postgres container. Foundation, 115 targeted frontend tests, SQL/upgrade/concurrency, static checks and dotenv-free production build pass within documented limits. Passed work preserved, resources stopped. [Evidence and preview](ISSUE_22_PHASE_2_FOUNDATION.md). | User reviews Phase 2 before Phase 3. |

| 2026-11-13 | Phase 3 | Phase 2 approved/committed/pushed `294f3bd`. Seven lights, confirmed accessible/native controls, seated use, bounded effects and read-only offline display implemented. 60 targeted frontend, 15 fixture tests and eight native browser journeys pass within documented limits. All temporary services stopped; [evidence/gallery](ISSUE_22_PHASE_3_LIGHTS.md). | User approved Review B and requested commit/push plus Phase 4. |

| 2026-11-13 | Phase 4 | Phase 3 approved/pushed `a5993bb`. TV/player/piano, three saved channels/tracks, local explicit listening and bounded audio integrated. 84 targeted frontend, 15 fixture and eight distinct browser journeys pass across selected runs. Chromium native audio/PCM passes; Windows WebKit unavailable-audio controls/visuals verified with explicit limits. 32 PNGs, reproducible assets and build recorded; all owned services stopped. [Review C](ISSUE_22_PHASE_4_MEDIA.md). | User approved Review C and requested commit/push plus Phase 5. |

| 2026-11-13 | Phase 5 | Phase 4 approved/pushed `f46ed4d`. Three lifecycle fixes, 90 distinct targeted frontend and 15 fixture tests; 26 distinct browser journeys pass across selected runs. All eight looks and both engines retain one canvas, 230 scene objects, 36 textures and 1765 frames; audio/cache/subscription bounds recorded. 56 original PNGs, build and cleanup complete. [Review/evidence](ISSUE_22_PHASE_5_LIFECYCLE.md). | User approved Phase 5 and requested commit/push plus Phase 6. |

| 2026-11-13 | Phase 6 preparation | Phase 5 approved/pushed `84a0c52`; main `c28a7f7` already included. Added required object asset and isolated object upgrade/race gate checks, dotenv-free build and format coverage. 28 runner tests pass. Handoff/release/recovery/device checklist prepared before the exact-clean-commit full gate. User approved sequential temporary verification; no PR or hosted deployment requested. | Read the exact receipt and final handoff for actual acceptance results; review before publication. |
