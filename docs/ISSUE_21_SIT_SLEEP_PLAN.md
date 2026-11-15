# Issue #21: sitting and sleeping on furniture

Issue: [#21](https://github.com/suryaansh2002/pocket-home/issues/21).

Branch: `feature/21-furniture-sit-sleep`, created from main `a5f7ba8`.

Status: **Phases 1–7 implemented and verified for review; draft PR #104 open**.
The user authorized all remaining phases together and approved temporary services
and the final local gate. One branch and one eventual PR. The implementation,
checks, findings and remaining review are tracked in
[production implementation and acceptance](ISSUE_21_IMPLEMENTATION.md).
Earlier Phase 1/2 evidence remains a historical checkpoint; pending review B
notes there are superseded by the user's approval.

## 1. The simple goal

Tap a sofa, walk to it and sit. Tap a bed, walk to it and lie down.
Your partner sees the same pose. Two people can use different spots on a
large enough sofa or bed. Walking, changing rooms or pressing Stand up gets
you out immediately; an animation must never trap the controls.

```mermaid
flowchart LR
    A[Tap furniture] --> B[Choose a reachable free spot]
    B --> C[Reserve it and walk over]
    C --> D[Sit or lie down]
    D --> E[Partner sees the pose]
    D --> F[Walk, Stand up, Edit or leave]
    F --> G[Release spot and restore movement]
```

This is an **art-first interaction feature**. Approve a small visual sample
before producing every pose or attaching the feature to every item.
Tests and design reviews happen throughout, rather than being left to the end.

## 2. What already exists

| Foundation | What we can reuse |
| --- | --- |
| Furniture interactions | `catalog.ts` has a launch action; `interactions.ts` finds card-table taps. Extend that route rather than adding a competing tap handler. |
| Rotation and flip | `itemPose.ts` resolves artwork and footprints. Interaction positions must follow the same model. |
| Room scope | Areas have IDs and visit epochs. A cancelled visit must invalidate unfinished interactions. |
| Partner transport | One house Realtime channel carries presence and movement. Extend it with small temporary interaction messages. |
| Character rendering | All eight stable character IDs share an Avatar renderer and layout descriptions. Preserve those identities. |
| Artwork research | Sitting-named source sheets exist, but compatibility with the shipped looks/furniture is unverified. Audit them first. |

The eight characters are Luke, Max, Chloe, Ella, Ari, Bea, Kai and Noor.
They use **two sprite formats**: LimeZu 16x32 cells and Bumblebee 32x32 cells.
Do not force either family into the other's crop or animation timing.

Corrections to the older issue text: there are eight characters, not four;
sitting-named files exist but do not prove direction/palette/pose compatibility;
and card-table interaction groundwork is already implemented.
This branch starts from main and does not import unmerged issue #7 work.
Accommodate #7's room-view lifetime changes when they reach main.

## 3. Player-facing design to review

Proposed defaults, subject to the visual reviews below:

- A small seat/bed affordance identifies usable furniture. Keep it quiet and
  use a static alternative under reduced motion.
- One tap chooses the nearest suitable free spot to that part of the furniture.
  Show the intended spot while approaching. If none is usable, give a short
  readable reason rather than walking into the object.
- A persistent, reachable **Stand up** action accompanies the pose. Floor taps
  and WASD/arrows also cancel it and resume movement.
- Two spots mean two independent people, not two avatars stacked in one place.
- A subtle Zzz identifies sleep. Reduced motion uses a still pose/static marker.
- Preview entrance/exit timing around 150–250 ms, then choose it by review.
  Logical cancellation happens immediately, regardless of animation timing.
- Preserve sound/volume preferences. Audition an optional short cue after the
  animation works; no automatic snoring or new background loop.

```text
                  SOFA
           +------------------+
           | spot A | spot B  |   separate places
           +------------------+
               ^        ^
            approach approach     walk here first

    Sitting on Cream sofa   [ Stand up ]
```

This is a concept, not final coordinates or a capacity promise. Phase 1 audits
which actual drawings comfortably hold one or two people.

## 4. Proposed architecture in plain terms

```mermaid
flowchart TD
    A[Catalogue: what each item allows] --> B[Geometry: where its spots are]
    B --> C[Controller: walk, sit, sleep, leave]
    C --> D[Avatar renderer: approved pose frames]
    C --> E[React: hint and Stand up button]
    C <--> F[Temporary seat coordinator]
    F <--> G[Existing Realtime channel]
    G <--> H[Partner's controller and renderer]
```

The catalogue describes the furniture. The controller decides what your
character does. The renderer draws it. Realtime lets both devices agree.
Phaser owns the canvas; React owns buttons and sheets.

### Furniture spots

Extend the existing action type with `sit` and `sleep`, retaining `launch`.
Each spot has a stable ID, approach/exit candidates, pose direction, anchor and
depth adjustment. View-specific adjustments belong with catalogue metadata,
not a long item-name switch inside RoomScene.

```mermaid
flowchart LR
    A[Item position, turn and flip] --> B[Resolve its actual view]
    B --> C[Transform spots and approach points]
    C --> D[Check free spot and walkable approach]
    D --> E[Walk to approach, then anchor pose]
```

Engineering details:

- Stable spot IDs survive flipping. Screen-left may change without changing
  the logical reservation. A saved placement-version change cancels the old pose.
- Reuse the clockwise-then-horizontal-flip convention. Approach tiles can lie
  **outside** the footprint: the bounded `transformItemTile` rejects those,
  so add/test a shared transform suitable for exterior points.
- Native alternate drawings are not always geometric rotations. Allow reviewed
  per-view anchor/direction overrides. Do not rotate a standing character bitmap
  to pretend it is sleeping.
- Furniture keeps blocking walking. Only a confirmed pose can anchor inside its
  footprint. Ordinary pathfinding must not walk through the sofa.
- Audit every current sofa/loveseat, bench, stool and bed. Decide armchair/chair
  coverage explicitly in Phase 1. Two-place capacity requires visual evidence;
  not every bed or sofa automatically holds two people.
- Every current furniture view needs an explicit allowed/blocked decision.
  Seating support requires approved art/anchors, not merely a decorating turn.
  The expanded review marks eight quarter-turned armchair views unavailable
  pending suitable native side art. Missing/unreviewed data disables only the
  interaction while movement and editing continue. Coverage includes proving
  those unavailable views offer no pose.
- Use an explicit default-deny item/view whitelist. Tables, counters, cabinets,
  lamps, baths, toilets and decor never gain Sit merely by being floor objects.
  Large approved sofas/double beds need two separate anchors/reservations so
  partners can sit/sleep together and stand independently; narrow pieces get one.

### One cancellable interaction controller

```mermaid
stateDiagram-v2
    [*] --> Standing
    Standing --> Reserving: tap usable furniture
    Reserving --> Approaching: spot granted
    Approaching --> Posed: arrived and revalidated
    Posed --> Standing: leave or cancel
    Reserving --> Standing: rejected, timeout or cancel
    Approaching --> Standing: blocked route, changed item or cancel
```

One owner decides movement and pose priority. A late network reply cannot
re-seat somebody after they walked away. Entering a pose cancels pet Play;
starting a pet interaction first releases a seat. Preserve card-table launches.

Cancel on walking input, Stand up, Edit, room/house/account change, leaving the
room view, backgrounding, offline/reconnect, teardown, or an occupied item being
moved, flipped, turned, transferred, stored or sold. Apply these rules whether
the hidden room view is retained or unmounted.

`updateMine()` currently writes idle/run every frame; `onItemsChanged()` rescues
avatars from blocked tiles. Both must consult the controller so they do not
overwrite a valid pose or repeatedly eject it from a bed.
Exit to a nearby free floor position, recomputing if an exit is blocked.
Editing an occupied item needs explicit release and placement handling: do not
mistake its seated occupant for a standing avatar blocking the item's own turn.
A cancelled drag must not silently re-seat the occupant.

### Agreeing on shared seats

A local `occupied` flag on each phone is insufficient. Proposed approach:
one coordinator in the live house session orders reservations. Eligible clients
elect the same coordinator deterministically from current connections.
It is a small data-layer reducer, independent of the visible room.

```mermaid
sequenceDiagram
    participant A as Your phone
    participant C as Live seat coordinator
    participant B as Partner's phone
    A->>C: Request spot A
    B->>C: Request spot A at almost the same time
    C-->>A: Reservation granted
    C-->>B: Spot A taken; another spot may be free
    A->>C: Reached approach; confirm pose
    C-->>A: Confirmed pose
    C-->>B: Show partner seated
```

Protocol design to prove before production wiring:

- One reservation/pose per user; one holder per item/spot. Reserve during the
  walk, use a bounded timeout and revalidate the item on arrival.
- Requests, cancellations and grants carry protocol version, connection identity,
  house/area/visit scope, request sequence and item placement version. Ignore
  duplicate, stale, foreign-scope and former-coordinator messages.
- Presence carries the latest confirmed pose for late joins. Broadcast carries
  requests/grants/releases and bounded liveness messages, not per-frame poses.
  Keep movement's idle/run format compatible with older clients.
- A connection-membership change differs from a presence metadata update.
  Updating a pose must not elect a new coordinator or clear all poses.
- A joining partner must see an already-seated person. Carry valid settled claims
  through coordinator handoff before new conflicting claims; do not make every
  join a global Stand up event.
- Connection loss clears local pose validity. Reconnect uses a fresh scope;
  old grants and saved copies cannot restore poses. During uncertainty, stop
  granting new spots and keep walking/standing up available.
- Bound reservation/liveness expiry using local monotonic timing and sequences,
  not comparisons between device clocks. Choose timeout and low-rate liveness
  budgets in Phase 1; never create a timer per animation frame.
- Detect multiple connections for the same account rather than relying on the
  existing `others[0]` projection. Proposed initial behavior: refuse new claims
  while the pose writer is ambiguous, without disabling ordinary walking.
- Negotiate an optional protocol capability. Older partners must not crash or
  become seat arbiters; show an update hint when shared poses cannot be negotiated.

Presence suits slow-changing state, and reconciliation can emit join/leave
together. Derive membership from the reconciled connection set rather than
treating every join callback as a new person. See the
[official Presence guide](https://supabase.com/docs/guides/realtime/presence).
Broadcast acknowledgement confirms server receipt, not a partner's accepted
reservation; define explicit application grants/confirmation. See the
[official Broadcast guide](https://supabase.com/docs/guides/realtime/broadcast).

This is cooperative, temporary client state. A transport receipt or a payload's
user ID is not an authenticated server lock. This plan does not claim database
exclusivity against modified clients or arbitrary network partitions. Prove
consistent connected play and safe convergence in simulation; never render two
accepted holders in one local spot. If strict server-enforced exclusion is
required, revisit the design explicitly: an atomic server lease changes the
issue's no-database-pose requirement.

No pose column, pose RPC or persistent seat table is proposed. Keep poses,
reservations and coordinator state out of offline snapshots, profile appearance,
movement animation enums and item ownership. No rewards depend on poses.

### Art and drawing order

Approve bent-leg sitting and genuine lying frames with per-pose body/head
anchors. Preserve faces, hair, clothes and native pixel scale. Audit the
sitting-named raw sheets and their mapping to today's shipped/recoloured looks
before drawing replacements.

Lying frames may need wider bounds than standing frames. Pose descriptors need
their own frame bounds/origins rather than blindly reusing standing dimensions.
Use only free, appropriately licensed source derivatives or original artwork;
pin inputs/recipes, record provenance and keep raw packs ignored.

Furniture is one flat sprite. Start with approved pose frames drawn at a reviewed
depth relative to that item; do not assume legs can be hidden behind cushions.
Any foreground cushion/blanket overlay needs an explicit asset preview rather
than an automatic crop applied to every item.

```text
Review at actual game scale:

  head/name readable?     pose on cushion/mattress?
           |                         |
       [character]              [furniture]
           +---- anchor + depth -----+

Also check two people, tall neighbouring furniture and every allowed turn/flip.
```

Keep idle/run sheets separate from pose rendering. Use a shared pose descriptor/
atlas recipe for both families, no per-frame composition and no new texture per
furniture copy or interaction. Register animations once, restore standing label/
foot ring on exit, and bound Zzz objects. Missing pose assets keep a visible
standing avatar with feedback rather than hiding or trapping the character.
Set measured texture/object/listener budgets after the proof; emulator FPS or
asset sizes do not establish physical iPhone performance.

## 5. Seven implementation phases

```mermaid
flowchart TD
    P1[1. Audit art and agree storyboard] --> R1{Review A: direction}
    R1 --> P2[2. Two-character visual proof]
    P2 --> R2{Review B: look and motion}
    R2 --> P3[3. Complete artwork and spots]
    P3 --> R3{Review C: coverage and alignment}
    R3 --> P4[4. Local tap, walk, pose and leave]
    P4 --> R4{Review D: controls and feel}
    R4 --> P5[5. Shared poses and seat agreement]
    P5 --> R5{Review E: two-player behavior}
    R5 --> P6[6. Phone polish and lifecycle stress]
    P6 --> R6{Review F: phone experience}
    R6 --> P7[7. Final verification and one PR]
```

Each review can send work back to its own phase. Agree material visual changes
before multiplying them across eight characters and the full furniture set.

| Phase | Work and concrete output | Checkpoint before proceeding |
| --- | --- | --- |
| **1. Audit and storyboard** | Inventory target items/views/spots and eight looks. Inspect sitting art, identify missing sleep/facing frames and record source/licence mapping. Draw tap/approach/pose/exit storyboards. Specify protocol invariants/test scenarios. | **A:** approve target furniture/capacities, art direction, tap/cancel behavior and proposed client-only consistency limits. |
| **2. Small visual proof** | One LimeZu and one Bumblebee character with a sofa, bed and backless stool. Stills, frame stepping, slow motion, short loops and real-scale room comparisons, isolated from production. | **B:** approve identity, silhouette, timing, label/ring position, depth and reduced-motion alternative. Iterate while the sample is small. |
| **3. Complete art and spot model** | Expand recipes to eight characters and required directions. Add spots and tested rotation/flip/exterior-approach geometry. Produce full item/view/character gallery and reproducible asset checks. | **C:** approve coverage/alignment, including two people on approved two-place pieces. No silent omission of difficult looks/views. |
| **4. Local interaction loop** | Wire one controller into input/pathfinding/Avatar and React affordances. Implement cancellation, blocked-path feedback, safe exit and edit/removal/view invalidation. Preserve card tables and pets. | **D:** actual phone-size review: tap once, walk, sit/sleep, Stand up and move away without sticky controls; keyboard and reduced motion too. |
| **5. Shared protocol** | Deterministic event simulations, then presence/broadcast. Test same-spot races, different spots, late join, handoff, duplicate tabs, lost/reordered messages and older clients. | **E:** two-player proof of consistent poses, one accepted holder per spot, late-join visibility and safe recovery with responsive movement. |
| **6. Phone polish and resilience** | Tune transitions/Zzz/optional cue, accessible feedback and safe areas. Stress pose cycles, edits/sales, screen/room changes, background/reconnect, offline and asset failure. Measure resource cleanup. | **F:** phone-size recordings and actual iPhone outcomes where available, clearly separating simulation from device evidence and unperformed checks. |
| **7. Acceptance and PR** | Synchronize main before final verification; update guide/spec/provenance/recovery notes. Approved final local checks, retained receipts and one PR. | **G:** verified code, accepted art/animation matrix, documented limits, stopped services and other-developer review; draft if device checks remain open. |

## 6. How we will review visuals

`docs/issue-21/phase-1/` now contains the offline audit, source playback,
contact sheets, storyboard, exact inventory and drawing starters.
Later `docs/issue-21/phase-N/` review folders do not exist yet.
Each milestone should provide a read-only HTML gallery/contact sheet openable
from VS Code, plus recorded clips once interaction exists. Label every sample
with character, furniture, facing, flip, motion mode and version.

| Evidence | What you judge |
| --- | --- |
| Native-scale still and enlarged nearest-neighbour crop | Character identity, clean limbs/clothes/pixels. |
| Stand → approach → entry → held pose → exit strip | The whole action, not just its final screenshot. |
| Normal speed, slow motion and frame stepping | Jumps, clipping, floating feet, awkward folds and label shifts. |
| Normal/reduced-motion pair | A quiet version that stays clear and usable. |
| Solo and two-person sofa/bed | Readability, position and easy escape for each person. |
| Furniture families and every supported turn/flip | Anchors/depth match the actual alternate drawings. |
| Two-device recording with interruptions | Both people agree and can move away immediately. |

### Review log

| Gate | Evidence/version | Decision and changes requested | Status |
| --- | --- | --- | --- |
| A: direction | [Phase 1 audit](ISSUE_21_PHASE_1_AUDIT.md), [expanded rotation proof](ISSUE_21_ROTATION_REVIEW.md) | User instructed closing the audit and proceeding with both existing styles and missing animations; this does not approve newly drawn art | Audit closed; art approval remains separate |
| B: small proof | [Phase 2](ISSUE_21_PHASE_2_ART_PROOF.md): eight looks, two styles, sit/sleep, transitions and passing renderer receipts | User approved and authorized all remaining phases together | Approved |
| C: full art/alignment | Approved Phase 2 pixels adopted; full geometry/asset checks | Automated checks pass; final in-app review remains | Implemented |
| D: local controls/feel | Controller/UI/Avatar regressions and actual-app journeys | Local checks complete; final user feel review remains | Ready for review |
| E: two-player behavior | Deterministic protocol tests and actual Realtime journeys | Local checks complete | Ready for review |
| F: phone polish | Reduced motion, labels, foregrounds, lifecycle and stress | Browser checks complete; physical iPhone review open | Ready for review |
| G: final review | Exact-code verification receipts and [draft PR #104](https://github.com/suryaansh2002/pocket-home/pull/104) | Remaining-only completion and cleanup recorded | Developer/device review pending |

Record rejected iterations and reasons so later phases do not restore unwanted
poses/timing. Visual approval and passing automation are separate evidence.

## 7. Tests and final checks

| Boundary | Regressions |
| --- | --- |
| Geometry | Supported turns/flips; exterior approaches; invalid/missing views; stable spots; blocked exits; pair capacity. |
| Controller | Cancel at every state; late grant; blocked route; no standing/run override of pose; immediate keyboard/floor escape. |
| Rendering/assets | Both families/eight looks; atlas bounds/hash; depth/label/ring restoration; missing assets; no per-cycle texture growth. |
| Sharing | Same-spot race and different-spot success; reordered/duplicate/lost packets; old leader; late join; duplicate tabs; version mismatch; reconnect. |
| Furniture changes | Move/flip/turn/transfer/store/sell while occupied; rejected/cancelled edits; partner exits; preserve placement validation. |
| App lifecycle | Room/house/account change; hidden or retained view; Settings/Shop; snapshots contain no poses; logout/teardown cleanup. |
| Existing features | Walking/typing, pet pat/Play/throw/return, card-table games, decorating, merged room styles, arrival notifications and sound preferences. |

Tests grow with each phase. Run affected checks after edits; avoid blanket
repetition of completed unchanged work. Before publication, use the agreed local
gate and same-commit resume when interrupted. Never transfer receipts to changed
code or describe an unperformed phone check as passed. Keep hosted Actions off
and use no paid services.

Ask before app servers, browsers, Docker or a persistent preview. Prefer static
review artifacts first. When approved, use sequential disposable stacks (up to
six containers), browsers one at a time and unit workers capped at two. Provide
the URL/shutdown command for a requested interactive preview; stop owned services
after temporary checks. Creating this plan starts none of those processes.

## 8. Related issues and scope boundaries

- **#10:** new native furniture views may change anchors. Cover current approved
  views; do not expand this into a full art-scavenging issue.
- **#13:** use the chosen character-description/recipe direction without building
  or waiting for the wardrobe screen. Future appearances need pose coverage.
- **#81:** coordinate tooling/provenance; pat/throw and new pet art stay there.
- **#22/#23/#24:** shared object toggles, hearts/coins, dim/goodnight mode,
  music and pet furniture occupancy remain separate work.
- **#7:** integrate room/view changes after they reach main; cancellation must
  work even when a canvas is retained behind another screen.
- No price/cap/ownership change or new database migration is expected. A
  server-enforced reservation alternative needs a separate design decision.

## 9. Tracker and current outcome

- [x] Create the issue branch directly from updated main.
- [x] Review the issue/comment and relevant code/art evidence.
- [x] Draft architecture, seven phases and visual-review gates.
- [x] User agreed the plan and authorized Phase 1.
- [x] Complete Phase 1 audit, storyboard, offline preview and drawing guide.
- [x] Build the user-requested all-view composition proof and explicit eligibility recipe.
- [x] User instructed closing the Phase 1 audit and proceeding with both styles.
- [x] Implement Phase 2's two-family art, entry/exit, shared choreography and renderer proof.
- [x] Complete approved temporary renderer checks and stop owned processes.
- [x] Review B: user accepts art/timing/alignment before adoption in Phase 3.
- [x] User approved Phase 2 and authorized completing Phases 3–7 together.
- [x] Finish production art/geometry, local controls and shared lease integration.
- [x] Finish remaining checks, cleanup and the single review PR.
- [x] Record implementation and automated evidence for gates A–G.
- [x] Final verification, cleanup, one pushed branch and one review PR: #104.
- [ ] Final physical iPhone animation/performance acceptance and other-developer review.

**Current result:** all planned production components and local verification are
complete on the same issue branch, with draft PR #104 open. See the
[implementation tracker](ISSUE_21_IMPLEMENTATION.md) for results, the retained
WebKit GPU fixture failure and successful isolated recheck, cleanup and remaining
human/device acceptance. Successful suites were not repeated after the user's
remaining-only instruction.
