# Issue #7: room navigation and individual room styles

> Current-main integration: [findings and checks](ISSUE_7_MAIN_INTEGRATION.md). The area-style migration is now **0026**, following main's 0025 baseline. Earlier phase evidence is historical.

Issue: [#7](https://github.com/suryaansh2002/pocket-home/issues/7), assigned to Aishwarya.
Branch: `feature/7-area-switcher`, created directly from updated main
`982f7806bebf7a333a05688692ec09fe3389366a` on 2026-11-06.

**Status: M1–M4 complete; Phase 5 acceptance/publication authorized on 2026-11-06.**
Draft [PR #103](https://github.com/suryaansh2002/pocket-home/pull/103) is open.
Current-main integration passed focused checks on 2026-11-12; physical iPhone
acceptance remains pending. See the integration note linked above for results
and the review of remaining assigned issues.
Keep every phase on this branch and deliver one PR. The user requested a preview
after Phase 1. [Foundation notes](ISSUE_7_PHASE_1_FOUNDATION.md) distinguish the
data-results preview from Phase 2's interactive game styling. Temporary database
verification passed and all owned services stopped. No publication or hosted
migration.

## The simple goal

Each room remembers its own walls and floor. Moving between rooms is easy to
reach on a phone. Your partner sees saved changes, and the whole house reopens
offline. Keep the working multi-room foundation.

```mermaid
flowchart LR
    H[Shared house] --> L[Living room: its own style]
    H --> K[Kitchen: its own style]
    H --> B[Bedroom: its own style]
    H --> T[Bathroom: its own style]
```

Example: mint kitchen walls and a grey kitchen floor do not change the bedroom.
Renaming Kitchen to Cooking corner does not lose its style or change its template.

## Requested additions: make the house feel more alive

The user requested more features for this issue on 2026-11-06. Add these six
features to the proposed scope. This extends the design, not implementation
authorization. Keep the five phases and one branch/PR.

| Feature | What the player gets | Phase |
| --- | --- | --- |
| **Room preview cards** | Cards show the wall/floor pairing and a few furniture icons, making each room easier to recognize | 3 |
| **Find your partner** | A live partner badge identifies their selected room; Go there opens that room on your device | 3, verified in 4 |
| **Try a style before applying** | See wall/floor changes on your own room, then Apply or Cancel; your partner sees only the confirmed style | 2 |
| **Ready-made looks** | Pick a coordinated wall/floor pair instead of choosing both separately | 2 |
| **Copy another room's style** | Copy walls/floor into the current room's preview without moving furniture or changing the source | 2 |
| **Gentle room transitions** | A short fade and the existing room-change cue make entering a room feel smoother | 3, verified in 4 |

The style preview is the largest addition: it needs a separate temporary draft
and careful cancellation/conflict handling. The other features reuse the room,
inventory, presence, tile-art and audio foundations. None requires a new coin
cost, art pack or appearance field beyond the core per-room styles.

### Room cards and finding your partner

```text
Rooms
+----------------------------------+
| [wall/floor preview + item icons] |
| Living room       Living room 1   |
| You are here                     |
+----------------------------------+
| [wall/floor preview + item icons] |
| Cooking corner    Kitchen 1      |
| Bo's selected room   [Go there]   |
+----------------------------------+
```

Cards use existing tiles and `SpriteIcon` artwork. They are a style/furnishing
summary, not a promised exact floor-plan screenshot. Do not start a Phaser game,
capture the live canvas or generate an image file for every card. Render only
the visible list content and avoid rebuilding previews on movement packets.
Names, styles and furnishing summaries follow confirmed house data.

The partner badge uses existing authenticated house presence. It describes the
partner's selected room, not whether they are actively walking or using Shop.
Show it only while connected with valid current presence and a known accessible
area. Clear it during reconnect/offline/disconnect; never infer live presence
from an offline snapshot or guess a room for an older client with no area ID.

```mermaid
flowchart LR
    P[Partner presence] --> B[Bo: Kitchen]
    B --> T[You tap Go there]
    T --> S[Existing room-selection path]
    S --> R[Your view enters Kitchen]
```

Go there changes only your local selection. It does not move the partner, set a
shared active room or add a follow mode. Use normal room-change guards, including
rollout availability and cancellation of any local edit/style draft.

### Style preview, coordinated looks and copying

Keep a single temporary style draft scoped to user, house, room and base
appearance revision. Manual choices, a preset or Copy style fill that same
draft. A preview bar labels the room and provides Apply style and Cancel.

```mermaid
flowchart TB
    M[Choose walls or floor] --> D[Temporary style draft]
    P[Pick a coordinated look] --> D
    C[Copy another room's style] --> D
    D --> V[Preview on your room]
    V --> A[Apply: save through the validated RPC]
    V --> X[Cancel: show the latest confirmed style]
    A --> S[Confirmed area store]
    S --> R[Partner and offline copy]
```

Try in room returns to the normal Room view with the draft override. Reuse its
one game; do not keep a second preview scene alive in Shop. RoomView resolves
the local override only for that exact room/scope. The confirmed area store,
partner payload and offline snapshot must never contain preview-only keys.

Keep a draft only within the room-styling flow. Cancel, selecting another room,
leaving that flow, signing out, going offline or disposing the styling-flow
owner clears it. Moving between Shop and Room inside that flow does not create
a second draft owner or game.
Opening/dismissing the room list alone does not clear it. Do not display the
furniture-edit and style-preview toolbars together. Apply failure retains the
draft for retry or cancel, while the confirmed style stays unchanged. A partner
update to that room invalidates the draft's base revision: require explicit
review before applying. Cancel restores the **latest** confirmed style, not an
old captured copy. Sound success occurs only after a confirmed save.
Disable Apply/Cancel while a save is pending. Leaving the flow during that save
is not a server rollback: reconcile the original room's committed result without
redirecting the new view or playing a stale confirmation.

Reuse the four [existing art-review pairings](ISSUE_2_PHASE_1_ASSET_REVIEW.md#proposed-floor-and-wall-pairings)
as candidate coordinated looks. Proposed labels, subject to visual review:

| Look | Wall | Floor |
| --- | --- | --- |
| Fresh Mint | `wall_mint` | `floor_grey` |
| Warm Sunshine | `wall_yellow` | `floor_default` |
| Cool Tiles | `wall_mint` | `floor_teal` |
| Woodland | `wall_wood` | `floor_default` |

Every look works in any room. It is a shortcut to two existing free theme keys,
not a room template, a furniture bundle or a new purchased entitlement. Persist
the resolved keys; do not require another preset table or saved preset ID.
Include the original default keys in valid theme choices.

Copy style chooses another owned room's latest confirmed wall/floor pair and
fills the target draft. It never copies inventory, layout, name, room type or
prices, and never changes the source. The rooms remain independent afterward.
Apply uses the target room's revision; a source update after copying does not
create a live link or silently replace the target draft.

### Room-change polish

Use a short fade on the existing room view, with an immediate switch for reduced
motion. Reuse the existing `room.change` sound and mute/volume rules; add no audio
pack or autoplay. Same-room selection and remote style updates stay quiet.

Logical selection and stale-input cleanup happen immediately, before the visual
effect. Rapid switches cancel superseded fades and only the latest destination
can finish. Bound active animation work to one transition; disposal/cancellation
must restore normal visibility. Never let a fade delay throw/drag cancellation,
paint an older room or leave a canvas invisible. Avoid flashes, expensive canvas
captures and an extra game instance.

## What is already done

#1 intentionally included minimum navigation so purchased rooms were usable.
Its [handoff](ISSUE_1_PR.md) explicitly leaves navigation polish and independent
room themes to #7. #2 supplies the existing artwork. This issue completes those
gaps; it does not rebuild switching or create another inventory system.

| Part | Evidence on main | Remaining work |
| --- | --- | --- |
| Room list, enter, rename, buy | `RoomNavigator.tsx`, `areaPurchases.ts` | Reuse; improve reach and selection clarity |
| Per-device room selection | `areas.ts`, user/house-scoped local storage | Preserve and regress reload/recovery |
| Furniture transfers and room collision | `RoomScene.setArea`, `FurnitureLayer.sync`, `areas.spec.ts` | Preserve existing store/switch/place flow |
| Independent partner views | Area-aware presence and visit epochs | Preserve; never follow a partner automatically |
| Whole-house offline copy | Snapshot v3 and older readers | Extend to individual styles |
| Wall/floor saving | Only house-level living-room fields; Shop disables themes elsewhere | Save styles for every room |
| Scene lifecycle | One game; synchronize current room objects | Reuse and measure bounded resources |
| Phone navigation | Top-left Rooms chip and bottom action dock | Propose thumb-reachable Rooms controls |

This is a read-only audit, not new runtime/device verification.

**Queue check:** #1/#2 are on main, so #7 is unblocked. CONTRIBUTING suggests
#13 before #7, but #13 requires the still-open #5 research PR #68. #6's PR #72
also remained open at planning time. Research PR #68 then merged into main;
before Phase 1 implementation, synchronize with reviewed main `ccb9560` through
merge `9f65e49`. Its research and harness changes are inherited from main, not
copied from an unmerged branch. No unmerged #6 work is imported here.

## Architecture: one appearance per room

An area already has a stable room ID and house ID. Propose adding `wall_key`,
`floor_key` and an increasing `theme_revision` to `areas`. Final field/RPC names
and the capability/version contract are a Phase 1 checkpoint. The implementation
uses `rooms.area_theme_contract_version = 1`; missing capability identifies the
legacy protocol. See the foundation notes for the final RPC/draft shapes.

```mermaid
flowchart TB
    A[Stable Kitchen room ID] --> W[Saved wall choice]
    A --> F[Saved floor choice]
    A --> V[Appearance revision]
    N[Custom room name] -. label only .-> A
```

- Backfill the living room from its current saved house-level themes.
- Give other existing and newly purchased rooms the current default pair.
- Use existing free wall/floor choices. No new art, prices or entitlements.
- Read styles through one shared resolver used by Shop and RoomView.
- Room names/templates do not decide where a theme is stored.

### Safe saving

Use a member-only Supabase RPC with explicit house/area IDs, the expected
revision and desired wall/floor pair. Validate membership, same-house ownership,
rollout availability and catalogue key kinds. Do not change coins or room caps.

```mermaid
sequenceDiagram
    participant Y as You
    participant S as Shop
    participant D as Database
    participant P as Partner
    Y->>S: Apply previewed mint walls in Kitchen
    S->>D: Kitchen ID + style + known revision
    D->>D: Validate and save atomically
    D-->>S: Confirm style and new revision
    D-->>P: Existing house realtime channel
    P->>P: Redraw if viewing Kitchen
```

Show a busy state and persist only the confirmed result. Keep local previews
separate. Failures leave confirmed data unchanged and retain the draft for
explicit retry or Cancel. A revision conflict refreshes the room
and explains that the partner changed it, rather than overwriting newer work.
Do not put a speculative style into the offline snapshot.

Capture user, house, area and request context on Apply. Switching rooms/accounts
while saving cannot redirect the result, close another room's UI or play a stale
confirmation. A committed change to the original room is recovered by resync.

### Preserve older living-room clients

Existing clients write `rooms.wall_key/floor_key` directly. Propose area styles
as the canonical model, with a validated bridge for starter living-room slot 1:

```mermaid
flowchart LR
    O[Older client: house theme fields] <--> B[Living-room compatibility bridge]
    B <--> A[Canonical area style]
    N[New client: area theme RPC] --> A
```

The bridge translates old writes into the canonical living-room appearance and
projects confirmed living-room styles into the old fields. Other rooms stay
independent. Changed-value guards prevent recursion/double revision bumps.
Use consistent **house then area** lock ordering, including legacy writes.
Test simultaneous old/new changes and unrelated house operations for deadlocks.
Keep direct authenticated writes to the new theme/revision fields unavailable;
do not use client-controlled flags/headers as authorization.

**M1 must prove this bridge before the new UI is enabled.** If it cannot provide
one authoritative result safely, review an alternative explicitly. Do not ship
two unsynchronized theme copies.

Use a versioned appearance capability/shape. A server without the migration
retains the current living-room behaviour and cannot enable per-room styling.
Malformed modern data is not a legacy server. Appearance readiness should not
unnecessarily disable unrelated walking or furniture operations.

The additive migration is **0026**, after current main's 0025. Prototype number
0022 was reassigned before release to preserve main's notification-history
migration. Hosted application remains a separate release step.

## Phone design: room actions near your thumb

Keep the current room name at the top as an orientation label. Propose adding
**Rooms** to the quiet bottom action dock. The top name becomes noninteractive,
avoiding two identically named Rooms buttons. This evolves the existing
[control-placement decision](ROOM_CONTROLS_DESIGN.md), subject to review.

```text
Normal room                         Edit mode
+-----------------------------+     +-----------------------------+
| House                Coins  |     | House                Coins  |
| Kitchen                     |     | Kitchen                     |
|                             |     |                             |
|          YOUR ROOM          |     |          YOUR ROOM          |
|                             |     | Selected item / draft       |
| Rooms | Nudge | Games | Edit |     | Rooms | Inventory | ...     |
|                             |     | Flip | Store | Done         |
+-----------------------------+     +-----------------------------+
| Room Quests Feed Pets Shop   |     | Room Quests Feed Pets Shop   |
```

This is a layout sketch. At 320px, edit controls need a deliberate grid/wrap and
reserved space; never squeeze every control into one row or cover a placing
chip. Keep at least 44px targets, safe-area spacing, keyboard focus, landscape
fit and reduced-motion behaviour. Retain one primary action in Edit mode.

Rooms opens the existing bottom sheet. Clearly mark the current row with a
visible marker and accessible state. Show custom name plus template/number.
Keep rename, capacity, buying and pending-purchase recovery. Reuse the complete,
paginated room collection and server limits; no fixed four-tab floor plan.

Shop shows **Walls for: Kitchen** / **Floors for: Kitchen**, with Change room
opening the same reusable room list. Use one selected room across Room and Shop,
not a hidden second Shop destination. Opening/dismissing the list keeps a draft;
actually selecting another room follows existing edit-cancellation rules.
The style section also offers coordinated looks, Copy style and Try in room.
The Room view's preview bar reserves layout space for Apply/Cancel.

React owns the dialog and controls, with one active room-list host per view.
Close stale dialogs on account/house/view changes. Do not duplicate room
selection, purchase state or the Phaser game.

## Sync, offline and rendering

```mermaid
flowchart TB
    D[Confirmed style for each room] --> A[Area store]
    A --> R[Your selected room and shared style resolver]
    R --> G[Existing Phaser scene]
    A --> O[Complete saved offline house]
    D --> P[Partner store and their own selected room]
```

Retain one game while switching. Reuse textures; replace current room objects
as needed. Redraw wall/floor tiles only when their resolved keys change. Theme
changes must not reset walking, cancel an unrelated edit or recreate the game.
Preserve furniture rotation/collision, living-room pet simulation and #60's
view-epoch cleanup of stale throws/drag input.

Reuse the existing house realtime subscription. Apply revisions monotonically
and resync after reconnect. Updating another room refreshes its metadata without
moving this player or redrawing this room. Retain room selection during refresh.

Propose a **v4 snapshot** containing complete room styles and revisions. Continue
reading v1/v2/v3 copies: preserve their living-room appearance and historical
non-living defaults when style data is absent. Test old writers against migrated
servers too; extra modern fields must not make mixed-version saved copies
unusable. Distinguish historical omissions from invalid v4 data.

All saved rooms remain viewable offline; every write remains disabled. Preserve
prompt-before-update PWA behaviour. Unknown future theme keys may render a safe
fallback while retaining the stored value; unrelated edits never rewrite them.

## Phases and checkpoints

| Phase | Work | Milestone and checks |
| --- | --- | --- |
| **1. Data and compatibility** | Additive migration, backfill, revisioned RPC, legacy bridge, version/readiness and temporary-draft contracts | **M1:** fresh/populated-upgrade SQL/integration checks preserve houses; outsiders/invalid keys rejected; concurrent old/new writes converge without deadlocks; presets/copy need no extra persistent fields |
| **2. Room styles and previews** | Shared resolver, explicit Shop target, local Try in room draft, coordinated looks, Copy style and confirmed Apply/Cancel | **M2:** previews stay private; Cancel restores latest confirmed style; copied/preset pairs save atomically; failures, conflicts and stale replies are covered |
| **3. Phone navigation and polish** | Thumb-accessible controls, room preview cards, current marker, live partner badge/Go there, Shop selection and bounded fades | **M3:** phone/landscape/desktop fit; correct live badges; one explicit Go there changes only the local view; no preview game per card |
| **4. Shared/offline/lifecycle** | Independent views, monotonic refresh, reconnect/presence expiry, v4/older snapshot support, draft cleanup and rapid-switch regressions | **M4:** no preview enters realtime/offline data; stale badges clear; superseded fades cannot leave the wrong room/invisible canvas; resources stay bounded and stale pet/drag input cannot leak |
| **5. Acceptance and one PR** | Full gate, actual-app screenshots of cards/partner/preview/applied/cancel states, docs and release/recovery notes | **M5:** exact clean-commit full local gate passes; owned services stop; one PR closes #7; device results recorded separately |

```mermaid
flowchart LR
    A[1: Save safely] --> B[2: Style each room]
    B --> C[3: Room cards, partner and transitions]
    C --> D[4: Sync and reopen offline]
    D --> E[5: Verify and review]
```

Add focused tests in each phase. Review milestones before continuing unless the
user authorizes a continuous run. Keep one branch and PR throughout.

## Finished result and acceptance checklist

- Existing room IDs/names, purchased rooms, caps, prices, coins, items and living
  style survive the migration. New rooms provision default styles exactly once.
- Only house members can change that house's rooms; key kinds, revision and
  rollout rules are validated. Changes are free and conflict-safe.
- Phone navigation is reachable in play/edit/Shop, with current-room context,
  clear focus, safe areas, large targets and no overflow/overlay collisions.
- Store/switch/place transfers and partner sync still work for rotated items.
- A Kitchen update never navigates the Bedroom viewer. Reload and reconnect
  restore the correct saved styles and local room selection.
- Preview, Apply failure and Cancel never publish a speculative style. Cancel
  after a partner update restores that latest confirmed style. All exit paths
  discard local preview state without dropping confirmed room metadata.
- Presets/copy change only the target wall/floor pair after explicit Apply;
  source styles, furniture, room names/templates, coins and item ownership stay
  intact. All four proposed looks use existing art and work in any room type.
- Room cards refresh from confirmed styles/furnishing changes, not every move
  packet. They do not allocate independent Phaser games or unbounded previews.
- Partner badges require connected valid presence. Go there uses normal guards,
  affects only this player's selection, and is unavailable for unknown rooms.
- Reduced motion switches immediately. Rapid navigation and disposal cancel
  superseded transitions; mute is respected and no old throw/drag state survives.
- The complete house opens offline with last confirmed styles; older copies
  remain readable and offline writes stay disabled.
- Repeated switching/theme changes do not grow canvases, textures, room objects,
  subscriptions or listeners. No stale throw, ghost, drag or movement input leaks.
- Compare before/after frame timings and preserve the 60 FPS target. Browser
  emulation does not establish mid-range physical-phone FPS; record real iPhone
  smoke/performance outcomes separately, including unperformed checks.
- Full unit, SQL, fresh/upgrade, Chromium and WebKit checks pass; screenshot and
  migration/release/recovery evidence accompanies the single review PR.

Ask before database/browser services or a preview. Cap unit workers at two,
run stacks and browser engines sequentially and stop owned services afterward.
No hosted Actions, paid services or hosted SQL is part of this planning request.
Full `scripts/pre_pr.py`, not `--fast`, is required on the exact clean commit
before any PR. Core gameplay must continue to work without FastAPI.

Garden (#9), pet roaming (#15), additional properties (#27), wardrobe (#13),
advanced sliders (#63), furniture interactions (#21/#22), room resizing and a
new door/map/3D navigation engine remain separate work.
Shared lighting/music belongs to #22; sleep/goodnight/together rewards to #23.
These additions introduce no room-editing rewards, bulk house makeover, new
furniture, new sound pack or automatic partner-follow mode.

## Tracker

- [x] Check assigned queue, issue, open PRs and dependency state.
- [x] Update main and create/switch to the new branch directly from it.
- [x] Audit current switching, styles, rendering, realtime, offline and tests.
- [x] Prepare the proposed architecture, simple diagrams and phases.
- [x] Extend the design with the six requested room/style/social polish features;
  update phase milestones and regression checks without starting implementation.
- [x] User reviews design and authorizes Phase 1, with a results preview afterward.
- [x] Synchronize reviewed main before implementation; preserve the design docs.
- [x] Implement Phase 1 migration, RPC/bridge, contract/draft helpers and tests.
- [x] Complete offline frontend and tooling checks.
- [x] Obtain temporary database-test approval; keep stacks sequential and app preview off.
- [x] Complete real database verification and stop all owned services.
- [x] Generate the read-only preview from confirmed disposable-database results.
- [x] Phase 1 / M1: data and compatibility complete.
- [x] Phase 2 / M2: individual room styles complete.
- [x] Phase 3 / M3: phone navigation complete.
- [x] Phase 4 / M4: shared/offline/lifecycle checks complete.
- [ ] Phase 5 / M5: final acceptance, exact-commit gate and one PR.

Phase 1 evidence: [foundation and findings](ISSUE_7_PHASE_1_FOUNDATION.md),
[read-only results preview](issue-7/phase-1/preview.html) and
[sanitized data](issue-7/phase-1/data.json). Passed: 920 frontend tests (27 new),
29 backend tooling/safety checks, 176 fresh integration cases (18 new), one
populated-upgrade/rollback/replay case, all 17 SQL suites, static checks and the
production/PWA build. The upgrade test exposed and verified a fix for deferred
integrity events blocking populated-house migration DDL. Temporary stacks ran
sequentially; their containers were removed and Docker Desktop stopped.
No app/browser preview or hosted migration was started in Phase 1.

Phase 1 checkpoint `d4f4bb1` was pushed at the user's request before Phase 2.
Phase 2 implements the shared resolver, explicit selected-room Shop target,
one private draft, four ready-made looks, Copy style and Apply/Cancel. The user
approved disposable Supabase/Realtime plus owned test API/app servers and
sequential Chromium/WebKit checks with screenshot artifacts. Stop every owned
service afterward; no persistent preview or hosted data changes. Unit workers
remain capped at two. M2 is complete: 946 frontend tests, static/build checks and
14 distinct browser checks per engine passed across sequential runs. Affected
styling journeys were rerun after layout fixes. The Windows WebKit display-buffer
limitation is locally reproduced and documented; physical iPhone visuals remain
outstanding. All owned services and Docker Desktop stopped. See the
[Phase 2 findings/results](ISSUE_7_PHASE_2_STYLING.md) and
[read-only screenshot gallery](issue-7/phase-2/preview.html).

Phase 2 checkpoint `7ed9187` is pushed at the user's request. Phase 3 now adds
thumb-accessible room selection, saved-style/furnishing cards, connected partner
badges/Go there and bounded reduced-motion-aware fades. The user approved owned
temporary database/Realtime/app/API services and sequential browser screenshots;
unit workers stayed capped at two and all services stopped afterward. M3 is
complete with its verified read-only preview:
977 frontend tests (31 new), 22 browser checks per engine, final keyboard-flow
checks and lint/typecheck/format/catalogue/build all pass. The placement rehearsal
caught and verified the stable reserved Edit viewport fix; the pet target lookup
now waits for actual rendered geometry after leaving Edit. All owned services
and Docker Desktop stopped. See [Phase 3 findings/results](ISSUE_7_PHASE_3_NAVIGATION.md)
and the [24-image screenshot gallery](issue-7/phase-3/preview.html). No hosted
data changes or persistent interactive preview. Physical iPhone acceptance
remains outstanding. Phase 3 checkpoint `bc3590a` is pushed at the user's request.

The user authorized Phase 4 implementation with a preview afterward.
[Phase 4 evidence](ISSUE_7_PHASE_4_OFFLINE_LIFECYCLE.md) tracks v4 snapshots,
historical/mixed-version compatibility, monotonic refresh, presence expiry and
repeated resource cleanup. M4 is complete: 1,005 frontend tests (28 new), 23
distinct browser journeys per engine across selected runs, three successful
WebKit artwork repetitions, final static checks and production/PWA build pass.
The [read-only preview](issue-7/phase-4/preview.html) retains 22 unchanged actual
screenshots and raw resource measurements. Both engines keep one canvas,
192 tiles, 25 textures and 201 objects through 72 switches/eight previews;
three game remounts also pass. The older artwork journey now waits for live
expansion readiness and the exact confirmed cached pose before reload. The
final ownership guard clears its own saved-copy/sign-out presence and protects
newer accounts. All owned services/containers and Docker Desktop stopped.
Physical iPhone acceptance remains outstanding. Keep one branch/PR and stop
before Phase 5's exact-clean-commit full gate.

The eventual full pre-PR gate now has 25 stages, including this separately owned
upgrade rehearsal. Record its exact SHA/counts/cleanup in the ignored receipt
and PR description so the receipt does not invalidate the tested commit.

The user authorized push and PR publication. Phase 4 is pushed; reviewed main
`6d53f97` is merged as `3d53924`, preserving the new character options, stable
Settings connection and nudge feedback. The [final handoff](ISSUE_7_PHASE_5_ACCEPTANCE.md)
records release/recovery checks and device limits. Run the full local gate on
the final clean commit, stop its approved temporary services, then push and open
one draft PR. Exact gate and publication outcomes belong in its description and
ignored receipt, not a tracked post-gate edit. Physical iPhone acceptance remains
unperformed; no further feature phase is planned.
