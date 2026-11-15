# Issue #21 — Phase 1: art audit and interaction storyboard

Date: 2026-11-12. Branch: `feature/21-furniture-sit-sleep`.

**Deliverables complete; visual review A pending.** This is an offline research
checkpoint, not a shipped furniture interaction. No Phase 2 implementation yet.
The user approved starting Phase 1 and wants to draw in the existing styles.

**Later follow-up:** the user requested all rotation/flip compositions, logical
eligibility and paired larger furniture. See the
[expanded review](ISSUE_21_ROTATION_REVIEW.md) for early pose-proof work and its
approved temporary browser checks. The original Phase 1 evidence below remains
an audit of existing sources; later new lying-body candidates are separate files.

Open [the offline gallery](issue-21/phase-1/index.html) in a desktop browser
(double-click the HTML file; no server needed), or inspect these files in VS Code:

- [Eight current looks](issue-21/phase-1/characters.png).
- [Existing sitting art in today's colours](issue-21/phase-1/source-sitting.png).
- [Bumblebee body/action audit](issue-21/phase-1/bumblebee-actions.png).
- [All furniture views](issue-21/phase-1/furniture-views.png).
- [Tap / approach / pose / leave storyboard](issue-21/phase-1/storyboard.png).
- [Drawing guide](ISSUE_21_DRAWING_GUIDE.md) and transparent starter sheets.

The gallery can step through existing source sequences, one group at a time,
at 2 or 6 FPS. Playback starts only on Play and pauses when hidden. This is
source-art inspection, not renderer/browser acceptance or a new pose animation.

## 1. What we found

| Family | Shipped characters | Existing format | Sit/sleep finding |
| --- | --- | --- | --- |
| LimeZu | Luke, Max, Chloe, Ella | 16x32, six frames per direction, right/up/left/down | `sit`, `sit2`, `sit3` exist. Reapplied the existing recolour recipe for review. Furniture fit, facing semantics and transitions remain unapproved. No dedicated sleep sheet in the inspected free character set. |
| Ordinary Bumblebee | Ari, Bea, Kai, Noor | 32x32, four frames per direction, same order | Eight source actions: Hurt, Idle, Interact, Jump, Punch, Run, Sword, Walk. No dedicated Sit/Sleep action. Inspected all 32 action/facing body sheets; these are standing/action references, not finished sit/sleep poses. |

Important correction: LimeZu's filename says `16x16`, but `sit` and `sit2` are
**twelve 32x32 cells**, two six-frame source groups. Splitting them into 16px
standing cells cuts characters in half. `sit3` is twelve 16x32 cells, also two
six-frame groups. Do not assume a four-direction standing layout for these files.
The gallery intentionally labels groups A/B until their intended use is approved
on furniture. These three variants do not establish complete pose coverage.

All eight existing LimeZu idle/run sheets were rebuilt in memory and compared
pixel for pixel with shipped files: **all matched**. The 144 review sitting cells
use those same hair/clothing substitutions. These are processed source derivatives,
not newly hand-drawn animation. No production assets were overwritten.

The original archives remain ignored. Their pinned hashes, individual source
hashes, native sizes and review-output hashes are in
[evidence.json](issue-21/phase-1/evidence.json). LimeZu edits retain the existing
[non-commercial restriction](issue-2/licenses/limezu-free.txt); Bumblebee retains
its [CC0 notice](issue-5/bumblebee/License_CC0.txt). Existing furniture permissions
remain in [ASSETS.md](ASSETS.md). No new pack is adopted or purchased.

## 2. Furniture inventory and proposed capacity

There are **26 candidates, 42 rotation views, 84 views including flips**:
eight beds, six sofas/loveseats, three benches, three stools, four chairs and
two armchairs. Include chairs/armchairs in the proposed coverage rather than
silently treating them as decorative. Nothing is enabled by this inventory.

Capacity is an initial art judgement, **not approved occupancy metadata**.
Six pieces are two-person candidates. Narrow drawings get one spot even when
the footprint/name sounds larger. In particular, `sofa_reading_blue` is only
18px wide and looks like a chair; its key must not imply two seats.

| Key | Action | Proposed spots | Current turns |
| --- | --- | --- | --- |
| bed_basic | Sleep | 1 | 0 |
| bed_cream | Sleep | 1 | 0 |
| bed_red | Sleep | 1 | 0 |
| bed_tall_cream | Sleep | 1 | 0 |
| bed_tall_blue | Sleep | 1 | 0 |
| bed_double_blue | Sleep | 2, prove fit | 0 |
| bed_double_olive | Sleep | 2, prove fit | 0 |
| bed_single_grey | Sleep | 1 | 0 |
| sofa_basic | Sit | 2, prove fit | 0 |
| sofa_cream | Sit | 2, prove fit | 0 |
| sofa_tan | Sit | 1 | 0 |
| sofa_cozy_rose | Sit | 2, prove fit | 0, 90, 180, 270 |
| sofa_cozy_grey | Sit | 2, prove fit | 0, 90, 180, 270 |
| sofa_reading_blue | Sit | 1 | 0 |
| bench | Sit | 1 initially | 0 |
| dining_bench_oak | Sit | 1 | 0 |
| bedroom_bench_cream | Sit | 1 | 0 |
| stool | Sit | 1 | 0 |
| vanity_stool | Sit | 1 | 0 |
| stool_round_oak | Sit | 1 | 0 |
| study_chair | Sit | 1 | 0 |
| study_rolling_chair | Sit | 1 | 0 |
| dining_chair_oak | Sit | 1 | 0, 90, 180, 270 |
| dining_chair_cream | Sit | 1 | 0, 90, 180, 270 |
| armchair_cozy_cream | Sit | 1 | 0, 90, 270 |
| armchair_cozy_grey | Sit | 1 | 0, 90, 270 |

All rows also allow horizontal flip today. Preserve keys, prices, footprints,
starter grants and current turn capabilities. Do not generate extra turns here.
Exact rectangles, dimensions, sheet hashes and character layouts come from the
actual catalogue in [catalogue.json](issue-21/phase-1/catalogue.json), not a copied
hand-maintained coordinate list.

Phase 3's eventual alignment matrix is **672 character/item/view combinations**
(8 × 84), including 128 bed and 544 sitting combinations. These are planned
review combinations, not passed tests. Start Phase 2 with Luke/Ari on Rose cosy
sofa, Blue double bed and Round stool, then audition pairs and alternate views.

## 3. Art direction and missing drawings

Preserve native pixel size, palette, face, hair and clothing. Draw new poses
for the existing characters rather than selecting a different character pack.

```mermaid
flowchart LR
    A[Current Luke and Ari references] --> B[Draw bent-leg sitting and genuine lying]
    B --> C[Inspect on sofa, bed and stool]
    C --> D{Review identity, shape and overlap}
    D -->|Adjust| B
    D -->|Approve| E[Expand to eight looks and all supported views]
```

- Audit existing LimeZu poses as reusable starting points; do not draw
  replacements merely because they are not shipped yet.
- Bumblebee needs pose drawings for body, clothes, shoes and hair. Where the
  existing wardrobe recipes use layers, keep editable pose layers aligned so
  later wardrobe work does not need unrelated flattened redraws.
- Sleep needs redrawn torso/legs and face treatment. A rotated standing bitmap,
  upright Hurt frame or Zzz above a standing avatar is not a sleeping pose.
- Start with a calm held pose; audition a tiny breathing/blink loop after the
  silhouette works. Enter/exit timing around 150–250ms is an audition range.
- Sitting templates use 32x32 cells; sleep templates reserve 48x48. These are
  **working canvases**, not final loader dimensions or permission to stretch art.
  Guides have rows right/up/left/down and columns enter/hold A/hold B/exit.
- Furniture is a flat image. Front/back sofa and chair views may need explicitly
  drawn foreground overlays to place limbs correctly. Blanket/cushion overlays
  require review and provenance; do not hide incorrect anatomy with a global crop.
- The existing quarter-turned armchair images need particular scrutiny:
  they are not proof that a seated character will look correct at those turns.
- Keep names readable and move the floor ring appropriately. No final anchors,
  depth offsets, overlay slices or exact new animation timings are approved yet.

## 4. Tap and cancellation storyboard

```mermaid
stateDiagram-v2
    [*] --> Standing
    Standing --> Waiting: tap free reachable spot
    Waiting --> Approaching: grant reservation
    Approaching --> Posed: arrival and pose confirmation
    Waiting --> Standing: reject, timeout, cancel
    Approaching --> Standing: input, obstacle or item change
    Posed --> Standing: Stand up, floor, keyboard or interruption
```

One tap chooses the nearest reachable free spot near the tap, with a stable-ID
tie break. Display the intended spot while walking. No route: “Can't reach this
spot.” Occupied: “This spot is taken.” Network uncertainty: “Try again when
connected.” Remain standing/movable on rejection; do not force a second action.

Standing up is immediate in logic, including while the short visual exit plays.
A 44px-or-larger Stand up control is available while posed. Floor taps/keyboard
also exit; do not swallow the first movement tap. Editing or changing furniture,
room, screen, account, connection or app visibility cancels. Re-entering a screen
does not restore an old pose. Starting a pet interaction releases furniture;
starting a pose clears armed Play/throw. Card-table taps keep launching Games.
Reduced motion uses held poses, a static hint and static sleep marker.

## 5. Protocol contract to implement and test later

No networking code is added in Phase 1. This defines the proposed limits and
fixtures for Phase 5, retaining the architecture's client-only tradeoff.

**Invariants:** at most one accepted holder per spot and one claim per user;
reserve before walking; confirm only after arrival/item/scope validation;
never accept a cancelled request or previous connection/coordinator grant.
No snapshot/profile/database persistence. An offline/ambiguous client cannot
start shared claims. Ordinary movement and local cancellation remain available.

Proposed initial configurable budgets, measured with local monotonic time:

| Budget | Proposal | Recovery |
| --- | --- | --- |
| Request/arrival confirmation | 2.5 seconds | Cancel attempt with feedback; ignore late reply. |
| Approach lease | 10 seconds; renew every 2 seconds | Recheck walk/item; 30-second absolute approach limit, then cancel. |
| Settled pose liveness | One update every 4 seconds; 12-second lease | Stop trusting expired claim; clear pose. No per-frame network events. |
| Coordinator handoff reconciliation | At most 3 seconds | Refuse new claims while unsettled; do not invent a grant if reconciliation fails. |

Use one bounded scheduler for the live house, not per-frame/per-furniture timers.
These are design values to test under latency/backgrounding, not performance or
network guarantees. Settled poses may last while renewed, but cannot keep an
expired connection alive. Membership comes from reconciled connection identities,
not every Presence metadata update. Handoff preserves only unexpired settled
claims from still-present connections, waits for their confirmation in the new
term, and declines ambiguous conflicts before reopening reservations. Joining
must not clear existing valid poses. Detect duplicate account connections and
block new claims while writer identity is ambiguous.

Every request/grant/confirmation/release carries protocol version, term,
connection identity, user, house, area, visit epoch, request sequence, item ID,
placement version and stable spot ID. Reuse movement view scoping, but keep its
idle/run enum compatible. Peers without pose support do not arbitrate claims;
retain movement and show an update hint instead of pretending shared poses work.

This is cooperative ephemeral coordination, **not a server-enforced lock**.
Modified clients and arbitrary network partitions cannot be promised strict
global exclusion. During uncertainty prefer visible standing recovery over
guessing seat ownership. Revisit server leases explicitly if strict exclusion
becomes necessary; do not sneak persistent pose state into this issue.

| Future scenario | Expected result |
| --- | --- |
| Simultaneous same-spot taps | One accepted holder, readable rejection for the other. |
| Two different spots | Both people pose without stacking. |
| Cancel before late grant/confirmation | No re-seating; next floor input still moves. |
| Item move/flip/turn/store/sell or rejected drag | Release and safely exit; cancelled edit does not auto-reseat. |
| No route or exits blocked | No walking through furniture; recompute safe floor/decline pose. |
| Late join or presence metadata refresh | Show valid pose; no spurious leader election/global Stand up. |
| Coordinator leaves | Reconcile valid remaining claims before new grants. |
| Loss/reordering/duplicates/expired grants | Reject stale messages and converge; no local double holder. |
| Duplicate tabs/old clients | Refuse ambiguous new claims, keep normal movement. |
| Room/account/screen/background/offline/reconnect | Fresh scope, released local pose; no saved-pose restore. |
| Repeated cycles / missing texture | Visible fallback, bounded objects/listeners/textures. |
| Pet Play and Games table | Preserve scopes, throw cancellation and existing launch route. |

## 6. Checkpoint and verification

Completed locally without app servers, browser automation, Docker or hosted data:

- Catalogue export: 8 characters, 26 exact candidates, 84 current views.
- Pixel match: 8 existing LimeZu idle/run recolours, all equal to shipped art.
- Source audit: 144 nonempty sitting cells; 32 Bumblebee body/action sheets.
- Reproducible artifacts: pinned archives/licences/inputs, native bounds and hashes;
  `--check` checks generated bytes without writing.
- Manual visual inspection of the generated PNGs; transparent drawing starters
  are not passed off as completed artwork.
- Static gallery checks: local links/images, script syntax, source-frame stepping,
  palette references and blank-sheet transparency. Browser rendering/phone
  acceptance have **not** been run or claimed.
- TypeScript typecheck, targeted exporter ESLint/Prettier and generator Ruff
  lint/format passed. A Node VM checked paused startup, separate six-frame A/B
  loops, 16px crops, slow timing, hidden/pagehide cleanup and stale image loads;
  this is source-player logic validation, not browser rendering evidence.

Commands, from the repo root (Node must match `.nvmrc`):

```powershell
frontend/node_modules/.bin/tsx.cmd frontend/scripts/review_furniture_interactions.ts
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_sit_sleep_audit.py
# Compare without writing:
frontend/node_modules/.bin/tsx.cmd frontend/scripts/review_furniture_interactions.ts --check
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_sit_sleep_audit.py --check
```

Generated review files are disposable outputs. **Copy drawing starters to
`art/original/character-poses/` before editing**; generation never touches that
working directory. Production builds load none of these review artifacts.

Review A remains pending: approve the existing-style drawing approach, proposed
26-item coverage/capacities, tap/exit storyboard and client-only consistency limits.
Phase 2 then draws/tests the small two-character sample; it must not expand to
the full 672-combination matrix before visual review B.
