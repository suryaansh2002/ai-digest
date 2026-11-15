# Issue #21 — rotated furniture and shared spots

**Visual review ready; production interactions are not enabled.** The user asked
to see poses on every current furniture variation, to restrict interactions to
logical seats/beds, and to let both partners use larger sofas/beds. This expands
the Phase 1 evidence into an early furniture-composition proof; it does not mark
Phase 2 or either visual gate approved.

Open [the self-contained gallery](issue-21/rotation-review/index.html) as a local
HTML file. No server or backend is needed. It contains its images/data inline.

## What to inspect

- Filter by item, turn, flip, seats/beds or unavailable views.
- Choose any of the four existing LimeZu looks for A and B.
- Choose **Only A**, **Only B** or **Both**. A single-seat piece never draws B.
- Play held-pose loops, slow to 2 FPS, step frames or use a reduced-motion still.
- Toggle spot anchors and the foreground crops to judge cushion/backrest/blanket
  layering. Those crops are explicit per-view review candidates, not automatic
  furniture slicing or approved production overlays.

Actual browser captures:

- [All eight Rose sofa views, both partners](issue-21/rotation-review/chromium/sofa-turns.png).
- [Both partners under the double-bed cover](issue-21/rotation-review/chromium/shared-bed.png).
- [Phone-width gallery in WebKit](issue-21/rotation-review/webkit/phone-review.png).
- [Animated sofa rotation sheet](issue-21/rotation-review/rotated-sofa-pair.gif)
  (motion reference; use the gallery's still/step mode if preferred).
- [All 84 view compositions](issue-21/rotation-review/all-views.png),
  [paired sofas](issue-21/rotation-review/paired-sofas.png) and
  [paired beds](issue-21/rotation-review/paired-beds.png).

These are research-gallery screenshots, not screenshots of working app controls.

## Logical eligibility — default deny

```mermaid
flowchart TD
    A[Tap an item] --> B{Explicit seat or bed rule?}
    B -->|No| X[No Sit or Sleep action]
    B -->|Yes| C{This view has approved art and spots?}
    C -->|No| X
    C -->|Yes| D{Free spot and reachable approach?}
    D -->|No| E[Explain and remain movable]
    D -->|Yes| F[Reserve that spot and approach]
```

The future game action must require **all** of: an explicit catalogue capability,
approved character pose/furniture view, a real seat/mattress anchor, a free spot,
walkable approach and safe exit. Rotation support alone is not seating support.
The current prototype implements the explicit view whitelist in review metadata;
it does not pretend production catalogue/pathfinding/networking is wired yet.

Eligible categories are sofas/loveseats, chairs/armchairs, benches, stools and beds.
Beds offer Sleep in this issue. Tables, kitchen counters, cupboards, lamps, baths,
toilets and decor get no Sit. Do not infer capacity from a price, key, name or
footprint. A future unknown item/view remains disabled until explicitly reviewed.

Coverage: **26 furniture candidates / 84 current turn-and-flip views**:

| Decision | Views | Meaning |
| --- | --- | --- |
| Candidate compositions | 76 | 60 sitting and 16 sleeping views; visual approval still pending. |
| Unavailable for sitting | 8 | Two cosy armchairs × two quarter-turns × normal/flip. |

The sideways armchairs are quarter-turned pictures without an approved upright
seating plane. They appear with a pink slash and a reason, with zero pose spots.
The chairs can retain their existing decorating turns while Sit stays disabled
in these views. Native side art belongs with #10 or a separately agreed art
addition; rotating a standing character cannot repair the perspective.
No new furniture rotations are invented: for example, beds currently have only
their base view and horizontal flip, so there is no bed-90° preview to misrepresent.

## Two partners, two independent spots

```text
    Large sofa                      Double bed
    +-------------------+           +-------------------+
    |  A       |   B    |           | pillow A | pillow B|
    +-------------------+           | sleeper A|sleeper B|
      approach   approach           +-------------------+

    A alone, B alone, or both. No third spot and no shared seat anchor.
```

Two-place candidates: Little sofa, Cream sofa, Rose cosy sofa, Grey cosy sofa,
Blue double bed and Olive double bed. Narrow pieces stay one-person candidates.
Their final approval must include Bumblebee's larger heads/body proportions too;
four LimeZu examples do not establish that every future appearance already fits.

Stable IDs A/B survive flips. A can become screen-right without becoming B.
Each supported turn has reviewed native-pixel hip/head anchors and drawing order;
native alternative artwork is not assumed to be a pure geometric bitmap rotation.
The review recipe is [explicit metadata](../frontend/art/furniture-interaction-review.json).
It uses crop pixels for visual audition, not production tile/pathfinding offsets.

In the production phase, each spot has its own reservation. Occupying A leaves B
available. Simultaneous claims for A grant one holder; each person can stand up
independently. The shared coordinator described in the main plan still needs
implementation and race/reconnect verification. This gallery does not simulate it.

## Artwork status

- All four existing LimeZu looks are shown. Three existing sitting sequences
  provide six candidate facing/side variants per character, retaining all 144
  source cells. Source frames are kept upright; furniture alone uses native views.
- There are **16 new lying-body candidate frames**: four characters × compact/full
  lengths × two subtle held frames. The code recipe preserves the current head/
  palette and redraws the torso, resting arms, legs, feet and closed-eye treatment.
  It does not rotate the complete standing bitmap. The bedding's explicit
  foreground crop places the lower body beneath its cover.
- These are original pixel-recipe derivatives for review, not accepted runtime
  sleeping art or completed entry/exit animations. Inspect eyes, folds, depth and
  alignment before adoption. Side/rear source sitting facings also remain subject
  to review; screenshot tests cannot approve anatomy or perspective.
- Bumblebee sitting/sleeping, label/ring behavior, real-scale Phaser integration
  and entry/exit animation are still pending. Do not claim all eight characters
  are complete. The original small two-family proof remains necessary.

Existing [LimeZu non-commercial restrictions](issue-2/licenses/limezu-free.txt)
and [furniture permissions](ASSETS.md) apply. Raw packs remain ignored. The
source code is the editable drawing recipe; generated atlas/contact sheets live
only in the review folder. Copy assets before editing generated PNGs.

## Checks and limits

- Six eligibility regressions pass: explicit/default-deny coverage; missing views;
  distinct in-bounds pair spots; stable mirrored IDs; disabled armchair views;
  single-seat limits and in-bounds foreground masks.
- TypeScript typecheck, targeted ESLint/Prettier, Python Ruff lint/format and
  generated-byte checks pass. Static validation confirms 160 nonempty pose cells,
  all 16 new lying-body frames preserve their character's source palette, and
  recipe/output hashes and documentation links match.
- Chromium and WebKit ran **sequentially**, from a local file, without app/API
  servers, Docker, personal dotenv files or audio. Both browsers closed afterward.
- Each engine checked **336 character/view draw combinations** (4 × 84), including
  zero avatars on unavailable views, one on single seats and two on pair layouts.
- Both engines verified independent A/B composition, a missing B on the stool,
  actual frame changes, reduced-motion stills, pagehide playback cleanup, no phone
  width overflow, zero external network requests and zero browser errors.
- Screenshots were visually inspected. Local gallery input/layering is verified;
  the tests do not establish pose approval, network occupancy, physical iPhone
  performance or production app behavior.

Commands from the repository root, using the pinned Node/Pillow environments:

```powershell
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_furniture_pose_review.py
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_furniture_pose_review.py --check
art/raw/.venv-art/Scripts/python.exe -m unittest discover -s frontend/scripts/tests -p test_furniture_pose_review.py -v
# Starts temporary browsers; ask first under the user's standing preference:
frontend/node_modules/.bin/tsx.cmd frontend/scripts/check_furniture_pose_review.ts
```

[Generated evidence](issue-21/rotation-review/evidence.json) pins input/output
hashes; engine folders retain scoped browser receipts. No production app code,
catalogue prices, ownership, schema or hosted state changed. No running preview
is left behind. Review A/B remain open; next finish the small Bumblebee proof and
review actual entry/exit frames before production integration.
