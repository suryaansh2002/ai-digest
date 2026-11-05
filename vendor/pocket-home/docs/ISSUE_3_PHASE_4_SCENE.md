# Issue #3 — Phase 4: native views, floor space and local footsteps

Date: 2026-11-04. Branch: `feature/3-furniture-rotation`.
The user approved Phase 4 and pushed existing work; the branch was pushed through
`63d1bfd` before this phase began. Phase 5 is a separate checkpoint.

**M4 complete locally.** Review this checkpoint before starting Phase 5.

## What this phase does

The room now uses the same answer for a piece's picture and occupied tiles.
Turning a 3×2 sofa gives a 2×3 footprint and a genuine side drawing. Flip mirrors
that chosen view. The picture itself is never spun sideways.

```mermaid
flowchart LR
    Item["Furniture + angle + flip"] --> Pose["Shared pose resolver"]
    Pose --> Picture["Native drawing, position and depth"]
    Pose --> Tiles["Occupied tiles"]
    Picture --> UI["Placed object, selection and preview"]
    Tiles --> UI
    Tiles --> Rules["Collision, avatar clearance and walking"]
```

This phase prepares the scene; the player-facing Rotate button and versioned
client saves are Phase 5. House rotation remains disabled. No hosted SQL was run.

## Artwork and catalogue

- Register the **two explicitly accepted rose/grey cosy sofas**, with four views
  each. The six nonzero crops come from the already approved Bitglow LRK source.
  Other scouted sets remain review candidates; no additional shop entry is added.
- Export a separate `facings.png` and `furnitureFacings.generated.json`, with
  native pixels and transparent gutters. The existing 113-frame atlas, metadata
  and notice reproduce byte-for-byte and remain unchanged.
- `art/furniture-facings.json` pins crops, source/permission hashes and Pillow
  13.0.0. The exporter has a checked separate output mode. Its synthetic tests
  need no raw packs. Local real-source checks use the isolated ignored art venv
  described in `frontend/art/README.md`; no backend dependency was changed.
- Catalogue IDs, 163 entries, 110-coin sofa prices, free starters and house rules
  are preserved. The generated SQL publishes `[0,90,180,270]` only for these two
  keys; the other 161 entries retain `[0]`. No house enablement is performed.
- Shop/grouped-inventory icons retain their base drawing. The new atlas/notice
  are included in the production PWA precache.

## Scene and geometry

`FurnitureLayer` resolves every placed/preview pose. Native frames have stable
angle-specific names on their own sheet. Changing the angle on the same item ID
or preview key updates the texture/frame, dimensions, flip, position and depth.
Selection and picking use the resolved footprint and actual drawn sprite.

Placement checks resolve **both the candidate and existing obstacles**. Room
edges, same-layer overlap, avatars and connected paths use the turned rectangle.
Both the avatar grid and living-room pet grid receive saved directions. Fractional
or nonfinite candidate tile coordinates are rejected. Server geometry remains
outside this issue; these changes do not claim to fix cross-player collision races.

Drag/placement anchors retain the top-left tile. Tall pictures may be grabbed
above their floor space; the drag offset includes that overhang instead of making
the object jump to the finger. Inventory previews retain the instance's angle and
flip. Rotation/flip/version changes cancel a stale in-progress drag. A view-epoch
refresh restores a hidden dragged sprite before cancelling its gesture.

An absent legacy angle reads as zero; malformed modern values are not silently
coerced. Strict data/schema/offline normalization and modern RPC writes remain
Phase 5. Rendering support alone does not make an older client rotation-aware.

## Optional footsteps

```mermaid
flowchart LR
    Walk["Actual local movement after collision checks"] --> Gate{"Opted in, audible, foreground and normal room play?"}
    Gate -->|Yes| Distance["Accumulate 16 pixels travelled"]
    Distance --> Cue["One avatar.step request"]
    Cue --> Engine["Phase 3 audio budget and volume"]
    Gate -->|No| Reset["Reset distance; stay quiet"]
```

- Off by default. Sound Effects and nonzero volume are required. The current
  default is the quiet wood-step cue; automatic floor-material selection is not
  introduced here.
- Count actual local walking, including supported offline walking. Held keys
  against a wall, idle frames, partner interpolation and wandering pets add no
  steps. Automatic step-aside corrections are not treated as deliberate walking.
- Reset on editing, inventory/pet/modal menus, preference changes, hidden state,
  room changes, corrections and scene disposal. There are no footstep timers or
  replay queues, and at most one request per update.
- Scene disposal is idempotent and stops later update work. When furniture blocks
  any remaining route tile, stop the route instead of deleting that tile and
  leaving a fragmented path. Tap walking also checks its actual next position.

## Verification and results

| Check | Result |
| --- | --- |
| Frontend suite | 797 passed / 86 files; final drag geometry also passed a focused 35-case rerun |
| Art exporter | Nine synthetic tests passed; original and facing real-source `--check` both passed |
| Scratch PostgreSQL 16 | All 21 migrations and 16 SQL suites passed with the current generated catalogue |
| Browser suite | Seven cases passed in each of Chromium and WebKit, including the final hidden-drag view-refresh regression; no skips |
| Static / production/PWA build | ESLint, TypeScript, Prettier, Python Ruff, catalogue/audio reproduction and build passed; atlas/notice confirmed in the 90-entry PWA cache |
| Visual inspection | Both captured native-view/flip matrices inspected; native drawings, independent flips, selection and ghost are correct |
| Resource cleanup | No art runner/server processes, port 4179 listener or Docker Desktop/backend process remain |

Native cases cover the old/new art and room galleries, all 16 sofa view/flip
combinations, same-key placed/ghost updates, real selection geometry and the real
RoomScene's walking/quiet conditions, offline local motion, blocked routes,
furniture corrections, view refreshes and disposal.

The hidden-drag refresh case arranges an in-progress drag directly in the read-only
scene fixture, then changes the real area-store view epoch. It verifies restoration
of the actual sprite without enabling a database save. Full client save/Realtime
journeys remain Phases 5–6. The build retains its existing large-chunk advisory.

Ignored logs are `frontend/test-results/issue3-phase4-{unit,final,chromium,webkit}.log`
and `backend/test-results/issue3-phase4-sql.log`. Screenshots are tracked below.

![Chromium native views and ghost](issue-3/phase-4-native-chromium.png)

[WebKit native view/flip proof](issue-3/phase-4-native-webkit.png) shows the same
drawings at its device pixel ratio. These fixtures use platform fonts rather
than the application's bundled fonts.

The initial browser fixture incorrectly rejected Phaser's same-origin image
blob URLs. The guard now checks origin, allowing those blobs while still rejecting
external/backend requests. The actual RoomScene fixture has only dummy client
configuration, never starts a session/backend, and verifies no backend traffic.
Real-time audio is disabled: movement counters prove request timing, not speaker
output. Phase 3 retains the separate native audio measurements and Windows
WebKit audio-API limitation. Physical listening/phone acceptance remains Phase 6.

No Supabase, FastAPI or interactive app preview was started. The user approved
one scratch database followed by a standalone Vite server and sequential browsers.
Docker was initially off; the owned scratch container was removed, and the
Docker Desktop instance started for it was stopped before the final browser runs.
Final process/listener checks confirmed cleanup. The isolated art venv remains
as an ignored reusable build tool; it runs no background process.

## Next: Phase 5

Add eligible Rotate controls and per-instance placement drafts; save full poses
with expected versions through the v2 RPC; reconcile failures/stale responses;
support partner updates and version-3 offline snapshots. Wire the reviewed
semantic gameplay cues and remove duplicate global wallet/result sound ownership.
Keep the feature off until both clients and rollout checks are ready.

Implementation reference: [Phaser 3.90 Image](https://docs.phaser.io/api-documentation/3.90.0/class/gameobjects-image).
