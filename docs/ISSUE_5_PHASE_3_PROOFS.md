# Issue #5 Phase 3: composed characters and room comparison

Date: 2026-11-05. Branch: `feature/5-wardrobe-sprite-research`.

Status: visual proofs and targeted automated checks complete; M3 user visual
review is pending. The user authorized Phase 3 and temporary rendering tests
after correcting an initial offline-only reply. Both browser jobs and their
owned Vite servers have stopped. No production appearance changes were made.

## Open these for review

- [Eight composed looks](issue-5/proofs/looks.png): native 1x and all directions
  at the Settings picker's 3x scale.
- [Animated looks](issue-5/proofs/motion.gif): every sample in every direction,
  idle and run at 2x. GIF timing/palette are for review; use PNG sheets and the
  renderer screenshots for fine pixel inspection.
- [Current versus new characters](issue-5/proofs/legacy-comparison.png): the
  four current characters and two Bumblebee outfits at identical pixel scales
  and frame-bottom alignment. No resizing to disguise the size difference.
- [Desktop room comparison](issue-5/proofs/rendering/chromium/room-desktop.png).
- [Phone-sized room, in front of sofa](issue-5/proofs/rendering/chromium/room-phone-front.png)
  and [behind sofa](issue-5/proofs/rendering/chromium/room-phone-behind.png).
- [WebKit review page](issue-5/proofs/rendering/webkit/proof-phone.png), including
  the name-spacing alternative and all sample thumbnails.

The room screenshots are from a real **Phaser 3 Canvas** proof using production
room tiles, the existing Avatar for the reference character, and the production
FurnitureLayer. The new avatar uses a separate review adapter. This is not the
authenticated app, WebGL verification, a physical iPhone or a saved character UI.
The 390 x 844 phone-sized viewport is emulated on desktop engines; the Safari
descriptor's DPR 2 produces larger screenshot bitmaps than Chromium's DPR 1.

## What the samples demonstrate

| Sample | Purpose |
| --- | --- |
| Ari: everyday / stripes / evening | One person in three outfits; skin, hair and eye layers stay identical |
| Ari / Bea / Kai / Noor / Sam | All five skin palettes and five hairstyle groups, with the same outfit layers |
| Copper buns: QA sample | Include the Phase 2 hair row 6 discrepancy for inspection rather than concealing it |

Names are review labels, not additions to the account picker. The pack still has
one body shape and eye colours rather than face sculpting. No body proportions,
beards, glasses or hats were invented to fill those gaps. Detailed sliders remain
[#63](https://github.com/suryaansh2002/pocket-home/issues/63).

The sampled clothing includes actual source shapes/colour variants, rather than
only recolouring today's fixed characters. The Phase 1 recolour-based characters
remain the comparison route; no unselected external pack was prepared.

## How it works

```mermaid
flowchart LR
    A[Person: skin, hair, eyes] --> C[Validated sample recipe]
    B[Outfit: top, bottoms, shoes] --> C
    C --> D[Combine source layers once]
    D --> E[Prepared idle and run sheets]
    E --> F[Play frames in the room proof]
```

The [recipe](../frontend/art/wardrobe-spike/looks.json) keeps person and outfit
choices separate. The [builder](../frontend/scripts/build_wardrobe_proof.py)
reads the pinned Phase 2 archive, verifies selected source fingerprints, then
combines native 32x32 cells in this proposed order:

`body → eyes → bottoms → shoes → tops → hair`.

Each sample has two **512 x 32** sheets: four frames for right/up/left/down,
16 frames per action. Eight samples produce **16 sheets and 256 composed frames**.
PNG files total **40,039 bytes**. Preparation happens outside the renderer;
the proof reuses prepared textures when changing samples and animations.

The builder validates source rows and bounded sample IDs. It compares actual
person/outfit component bytes across the comparison groups and checks all RGBA
channels to ensure outfit edits only change pixels within the old/new clothing
regions. The generated manifest records component/output fingerprints and frame
bounds. These checks cover this chosen sample set, not every possible outfit.

Runtime proof code is under
[frontend/art/wardrobe-spike/](../frontend/art/wardrobe-spike/index.html), reached
through a standalone art-test entry. It supplies the 32x32/four-frame descriptor
without changing production `characters.ts`, Avatar, RoomScene or profile data.
Room furniture still uses catalogue geometry/depth and existing prepared art.
This scene has a clear-lane motion demonstration, not game collision/pathfinding.

## Findings and decisions to review

1. **Native size is visibly different.** Bumblebee has a taller, more rounded
   appearance than the current characters. This remains visible beside the
   existing furniture. The proof preserves source pixels and scale; production
   adoption still needs user acceptance of the look.
2. **A fixed 16-pixel crop is unsuitable.** Some hair is 20 pixels wide. The
   proof keeps a 32x32 cell, bottom-centre origin, sprite feet at world `y + 8`,
   and the same ring/depth conventions. Movement remains configured at 56 world
   pixels/second; it does not depend on animation frame count.
3. **Name spacing is tight.** The sampled frame bounds leave as little as one
   world pixel below the existing name position. The review checkbox moves only
   the new name four pixels up, giving five pixels in the tightest sample.
   No production label offset has changed or been selected yet.
4. **Timing is an audition.** Idle uses 4 fps and run 8 fps, preserving the
   current one-second/half-second loop durations. Current references still use
   their existing 6/12 fps. Source timing is unspecified; visual approval of
   cadence and possible foot sliding remains pending.
5. **Layering is promising, not exhaustive.** The selected hair/clothes align
   in the prepared directional proofs. Browser checks cover frame selection,
   depth ordering and basic name/feet alignment. Review all frames/overlap risks
   before widening the sample catalogue in Phase 4.
6. **Known source limitations remain.** Copper-bun outline differences were
   preserved. Hurt/Sword blanks and the unresolved Sword filename are excluded
   from this proof. Generic Interact does not establish sit/sleep/pat/throw poses.

The 16 sample sheets represent **1 MiB of base RGBA pixels** before browser
copies, GPU resources or other room textures. This is arithmetic, not a measured
runtime memory result or a cache budget. Phase 4 still needs bounded preparation,
cache and resource evidence. Do not preload the full combination space.

## Verification results

| Check | Result |
| --- | --- |
| Source audit and Phase 1 references | Both existing `--check` commands pass |
| Composed sample regeneration | All 20 generated proof artifacts reproduce byte-for-byte |
| Identity/outfit independence | Component-byte checks and clothing-region RGBA checks pass |
| Chromium | 4 targeted browser checks pass |
| WebKit | 4 targeted browser checks pass, run after Chromium |
| TypeScript | `npm run typecheck` and the build's TypeScript step pass |
| ESLint / formatting | App lint, explicit prototype ESLint and targeted Prettier checks pass |
| Python style | Ruff check/format pass for the three character review tools |
| Product build | Passes; prototype assets/URLs absent from product output |
| Visual inspection | Contact sheets and retained room/page screenshots inspected; user approval pending |

The [browser checks](../frontend/art-e2e/wardrobe.spec.ts) exercise all eight looks
x two actions x four directions in each engine, verify native frame sizes/counts
and audition rates, observe animation progress, and check:

- Sample changes keep the texture count stable and load no non-loopback resources.
  Phaser's same-origin blob image URLs are included as local resources.
- Person/outfit comparison component hashes and feet/depth remain consistent.
- The optional name spacing changes only the label position.
- Front/behind-sofa depth, motion, 390px-width resizing, 4:3 room aspect and no
  horizontal page overflow.
- Reduced-motion initial pause and idempotent renderer disposal.

An initial fixture assertion misclassified local blob URLs as external requests;
it now checks URL origin. Another assertion targeted a fieldset instead of an
interactive descendant; it now verifies the disabled select. A real preview
layout problem also surfaced: the desktop canvas's intrinsic height kept the
phone container tall. Positioning the canvas inside the aspect-ratio container
fixed it, and the browser regression now checks height as well as width.
No production defect fix is claimed by these fixture changes.

[Renderer evidence](issue-5/proofs/rendering/evidence.json) records tool versions,
scope, eight passing checks and eight screenshot fingerprints/dimensions. Browser
tests use one owned loopback Vite server and one headless engine at a time, no
Docker, Supabase, personal dotenv files or audio. Owned jobs stopped afterward;
no interactive preview remains running. Physical listening/device results,
authenticated save/partner/offline flows and the full pre-PR gate were not run.

## Reproduce and review

From the repository root, with the existing free ZIP at its Phase 2 raw path:

```powershell
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_wardrobe_proof.py
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_wardrobe_proof.py --check
```

Use the existing pinned Pillow 13.0.0 environment. The raw pack is read in memory;
no source/production files are overwritten. The recipe is version-controlled;
generated sheets/manifest stay under the prototype's `generated/` folder, while
contact sheets and GIF stay under `docs/issue-5/proofs/`. Screenshot evidence is
captured separately by the browser tests and is not rebuilt by this Python tool.

For approved temporary verification, from `frontend/`, using the pinned Node:

```powershell
npm.cmd run test:art:browser -- wardrobe.spec.ts --project chromium --workers 1
npm.cmd run test:art:browser -- wardrobe.spec.ts --project webkit --workers 1
```

Each command owns/stops its server; keep engines sequential. The normal build
does not import the proof into the app or PWA precache. Existing guide behaviour
is unchanged. If a persistent interactive preview is requested later, obtain
approval first; the standalone page is `/art/wardrobe-spike/` on the approved
art server. Ctrl+C stops that server. No such server is left running now.

## Checkpoint and next phase

- [x] Prepare reproducible native layered looks without modifying production art.
- [x] Show one person in several outfits and the same outfit on several people.
- [x] Show all four directions and all sampled idle/run frames.
- [x] Compare current and proposed art at native/picker and room scale.
- [x] Verify the isolated renderer sequentially in Chromium and WebKit.
- [x] Record style, layout, timing and source-art limits; stop owned services.
- [ ] M3: user accepts the visual direction, native size and proposed label/timing choices.

After this review, Phase 4 should add transformation/validation regressions,
sample source edge cases and directional overlap risks, and measure preparation
and bounded texture/cache behaviour. It should verify that old character IDs
and production assets remain intact. Production creator UI, persistence and
partner/offline synchronisation remain the later implementation handoff.
