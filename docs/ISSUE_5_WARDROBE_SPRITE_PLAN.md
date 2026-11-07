# Issue #5: choosing how character customisation should work

Issue: [#5](https://github.com/suryaansh2002/pocket-home/issues/5)

Branch: `feature/5-wardrobe-sprite-research`

Created from `main` at `cedf647139fc98c221e63cdc37cfd587292012d7`.
Before the PR, synchronized with main `11dba6f`, which merges pet fix PR #62.

Date: 2026-11-05 (Asia/Singapore).

Status: Phase 3 is pushed at `2a7705f`.
[Phase 4 verification](ISSUE_5_PHASE_4_VERIFICATION.md) is complete, including
seven passing checks per engine in approved sequential Chromium/WebKit runs.
Owned services stopped. The user authorized Phase 5 after the technical results.
The [final recommendation and handoff](ISSUE_5_PHASE_5_RECOMMENDATION.md) is
prepared: recommend Bumblebee layers and a shared basic creator/wardrobe in #13.
Final visual choices, production scope and M5 acceptance remain under review.
The user requested the single #5 PR and approved its full local gate. The
[PR handoff](ISSUE_5_PR_HANDOFF.md) explains the review package and where final
exact-commit verification/publication results are recorded.
See [Phase 1 evidence](ISSUE_5_PHASE_1_BASELINE.md) and the
[Phase 2 shortlist](ISSUE_5_PHASE_2_SCOUTING.md) and
[Bumblebee archive findings](ISSUE_5_PHASE_2_BUMBLEBEE.md). Its embedded CC0 notice,
188 PNGs, core layer rows and four-frame cycles are verified. The user authorized
moving from M2 into visual proofs, without selecting production size/timing yet.
The user expanded the design to include customising the character
itself, inspired by Sims/Skyrim character creation, as well as clothing.
Implementation checkpoints below remain subject to review.

## The simple goal

Find a free, practical way to build a personal character, then dress that
character, while keeping the game's current pixel style and smooth movement.

This issue produces a recommendation and visual proof for a character creator
and wardrobe foundation. The existing #13 wardrobe work is the intended handoff
for clothing UI, saved appearance data and partner synchronisation. A full
character creator broadens that scope: Phase 5 must recommend whether to expand
#13 or track the creator separately, for review before production work. Extra
ready-made playable characters remain coordinated with #6. Genuine sit/sleep
and pat/throw poses must coordinate with #21 and #61 rather than being invented
inside this spike. This plan does not change those GitHub issues automatically.

```mermaid
flowchart LR
    A[Research free artwork] --> B[Make small visual examples]
    B --> C[Compare look, rights and cost]
    C --> D[Choose an approach together]
    D --> E[Agree creator and wardrobe implementation scope]
    E --> F[Later production work]
```

One branch and one eventual PR for #5. The pet work in
[PR #62](https://github.com/suryaansh2002/pocket-home/pull/62) was separate during
the research phases and is now inherited through merged main `11dba6f`.
The final PR compares against that current main rather than duplicating #62.

## What we have today

Verified from the current source and PNG headers:

- Four choices: Luke, Max, Chloe and Ella, using stable IDs `char_01`–`char_04`.
- `make_characters.py` recolours selected source colours, mainly hair and one
  top. It does not currently provide separate clothing layers or region masks.
- Each character has idle and run sheets, each **384 × 32 pixels**.
- Each sheet has 24 frames: **six 16 × 32 frames for each of four directions**,
  ordered right, up, left, down.
- The renderer uses one character sprite, with a separate name label and accent
  ring. Consistent feet position and drawing depth keep it aligned to the room.
- Settings stores `profiles.character_key`; live presence sends the character
  key, and offline snapshots contain profile/member data.
- The existing asset register records restrictions on the current free source.
  Recheck source-specific terms during scouting; a free download is not proof
  that every layer, modification or redistribution is permitted.

```mermaid
flowchart LR
    A[Pick Luke, Max, Chloe or Ella] --> B[Saved character ID]
    B --> C[Load two finished image sheets]
    C --> D[Play idle or run frames]
```

Reference files:
[character definitions](../frontend/src/game/characters.ts),
[current generator](../frontend/scripts/make_characters.py),
[avatar rendering](../frontend/src/game/entities/Avatar.ts),
[scene loading](../frontend/src/game/scenes/RoomScene.ts),
[Settings](../frontend/src/features/settings/SettingsScreen.tsx),
[presence](../frontend/src/data/live.ts),
[offline snapshots](../frontend/src/data/offline.ts) and
[asset register](ASSETS.md).

## New scope: create the person, then choose their clothes

Sims/Skyrim is the inspiration for the freedom of choice. The proposed first
version uses clear presets and colour choices that remain visible in our small
pixel characters. Detailed face sliders, arbitrary height scaling and sculpting
are deferred to [issue #63](https://github.com/suryaansh2002/pocket-home/issues/63),
created at the user's request. They do not block this research. At a 16 × 32 frame size,
some facial differences may be too small to read in the room.

| Part | Choices to investigate | Acceptance requirement |
| --- | --- | --- |
| Body/base | Several silhouettes or build presets | Genuine matching artwork in every supported direction and animation; do not stretch one drawing to simulate a new body |
| Skin | A useful range of skin-tone palettes | Preserve shading and keep skin changes separate from clothing and hair |
| Face | Distinct face presets; eyes, brows or expressions where readable | Show the difference at actual game size; reject controls that have no visible result |
| Hair | Hairstyles and hair colours | Correct side/back views, alignment and overlap with clothing/headwear |
| Facial hair and marks | Optional beard/moustache, freckles or other visible details | Include only where licensed artwork, readability and frame coverage support them |
| Clothing | Tops, bottoms, shoes or complete outfits, depending on the source | Pieces must fit each supported base and work while walking |
| Accessories | Glasses, hats and other suitable pieces | Correct directional overlap; document combinations that cannot be worn together |

These are research targets, not an approved asset catalogue. A source may supply
complete presets instead of interchangeable faces/bodies; record that difference
rather than claiming full customisation. Offer supported combinations without
unnecessary gender restrictions. Names and the existing accent ring remain
separate from the character's appearance.

```mermaid
flowchart TB
    A[Your character] --> B[The person]
    A --> C[What they wear]
    B --> D[Body preset and skin tone]
    B --> E[Face, hair and optional details]
    C --> F[Clothes and shoes]
    C --> G[Hats, glasses and accessories]
    D --> H[One consistent animated character]
    E --> H
    F --> H
    G --> H
```

The user should be able to change clothing later without resetting their face,
skin or hair. Whether the creator appears at first login, in Settings, or both
is a production design decision for the handoff. This research adds no coin
prices, paid appearance choices or purchase rules.

## Two approaches to compare

| Approach | Simple explanation | What it can offer | Main question |
| --- | --- | --- | --- |
| A: recolour or expand complete presets | Keep a drawing; change approved skin/hair/clothing regions, or select another verified complete base | Familiar look, colour choices and a smaller preset-based creator | Can we isolate each region and provide enough meaningful variety without promising unsupported face/body changes? |
| B: use separate body/face/hair/clothing pieces | Combine a compatible base, appearance details, clothing and accessories | More personal characters and independently changeable outfits | Can we find compatible free pieces with matching art, frames and usable licence terms across the supported bases? |

```mermaid
flowchart TB
    A[Customise a character] --> B[Option A: change colours]
    A --> C[Option B: combine pieces]
    B --> D[Same drawing with approved colour choices]
    C --> E[Different supported body, hair or clothing shapes]
    D --> F[Compare both in the same room]
    E --> F
```

Phase 5 recommends option B using Bumblebee's verified free layers, while
retaining existing presets. This recommendation is not production adoption:
style/size/timing still need final visual acceptance. The pack supports one body
shape with skin, hair, eyes and clothing choices, not a face/body sculptor.
If that style is rejected, return to the narrower preset/recolour option or a
new candidate proof rather than presenting unsupported creator controls.

## Proposed technical design

Keep the existing avatar renderer as the target. The prototype prepares an
appearance outside the animation loop and produces a compatible sheet, instead
of rebuilding images on every walking frame.

```mermaid
flowchart LR
    A[Choose body, skin, face and hair] --> B[Choose clothes and accessories]
    B --> V[Check supported combinations]
    V --> C[Prepare the finished appearance once]
    C --> D[Reuse its cached image sheets]
    D --> E[Existing idle and run animation]
```

For A, prototype explicit masks/regions or proven colour mappings. A global
colour replacement can accidentally affect the same colour elsewhere; preserve
alpha and shading, and test pixels outside the intended region.

For B, compare two ways of displaying the pieces:

- Combine them into one sheet before rendering, using a documented layer order.
- Keep separate rendering layers if overlaps/directions genuinely require them.

The prototype should prefer one finished sheet where it works with the current
renderer. Separate layers are an option to measure, not an approved production
rewrite. Check all directions: hair, hats and clothing can overlap differently
when facing away or sideways.

Phase 2 evidence establishes that Bumblebee needs a 32x32, four-frame core
layout, not today's 16x32, six-frame assumption. Its core hair exceeds a centred
16-pixel crop. Phase 3 should compare it using a separate descriptor/adapter in
the review proof, preserving native art and world feet/movement alignment.
Production loader/renderer changes require a later reviewed implementation.
The pack supplies one body shape, skin palettes and eye colours; it does not
establish alternate body builds or editable face shapes.

### Keep personal features separate from the outfit

The future appearance description should have three simple parts. These are
design concepts, not a database schema or API being added in this issue:

```mermaid
flowchart LR
    A[Person: body, skin, face, hair and details] --> D[Validated appearance recipe]
    B[Outfit: clothes, shoes and accessories] --> D
    C[Recipe and artwork version] --> D
    D --> E[Compatible prepared animation sheets]
```

Each choice needs a stable identifier and a defined set of compatible bases,
directions and actions. Unsupported combinations must be explained or excluded
in a future picker. Missing/retired choices and older recipes need a documented
fallback; legacy `character_key` values must still map to the four current looks.
Prototype this mapping without changing saved profiles or live presence.

Body differences must keep a consistent feet anchor, room position and movement
rules. A wider-looking character must not unexpectedly change collision or
interaction reach. If a candidate needs a larger frame or revised attachment
points, document the renderer, name/ring, depth and clipping implications and
bring the change to review; do not quietly alter gameplay geometry.

### Avoid creating every possible outfit

```mermaid
flowchart TB
    A[Many possible combinations] --> B[Prepare only the displayed looks]
    B --> C[Your character, partner and a small preview set]
    C --> D[Reuse matching sheets]
    D --> E[Release unused sheets within a measured cache budget]
```

For illustration, four bases × eight hair colours × eight tops × eight bottoms
would already make 2,048 looks. Those are example choices, not an agreed catalogue.
Do not preload that whole combination space or generate textures every frame.

At today's dimensions, one uncompressed RGBA sheet is approximately
`384 × 32 × 4 = 48 KiB`; idle plus run is approximately 96 KiB per look.
The eight current sheets total approximately 384 KiB at that base level.
These are arithmetic estimates, not measured browser/GPU memory: decoding,
copies, texture handling and preview images add overhead. Phase 4 must report
those distinctions and avoid treating PNG download size as texture memory.

A future cache key should identify the base/body, skin/face/hair details, outfit and
asset/layout version. The cache budget and eviction policy are decisions for
the recommendation, based on measurements. Existing character IDs and defaults
remain the fallback; this spike does not migrate profiles.

## Phases and checkpoints

| Phase | Work | Deliverable / milestone | Review checkpoint |
| --- | --- | --- | --- |
| 1: baseline and capability map | Capture the four current characters, layout, anchors, rights and integration points; map each requested body/face/hair/outfit choice to current support or missing art | M1: reference sheet, capability map and compatibility checklist | Agree the target choices and what must stay consistent |
| 2: scout and shortlist | Check official free sources for body/skin/face/hair variety as well as clothing; compare presets/recolouring with interchangeable pieces | M2: rights and capability matrix with images, compatible bases, missing frames and rejection reasons | Review which creator features the shortlist can genuinely support |
| 3: make visual proofs | Show distinct person presets/details and outfit changes on the same person; make a layered proof if eligible | M3: native-size and game-scale idle/run examples in all directions | Review readable differences, personal variety and outfit independence; select a route or revise it |
| 4: verify practicality | Check frame integrity, masks, directional overlaps, base compatibility, anchors, fallbacks, reproducibility and resource costs | M4: tests and measured comparison across representative supported combinations | Confirm the creator works in motion without breaking movement or exhausting memory |
| 5: recommend and hand off | Record the decision, supported controls, missing art and effort estimates; agree #6/#13 or a separate creator follow-up, with #21/#61 pose implications | M5: decision record and creator/wardrobe implementation handoff | Review one #5 PR; approve the production issue split and implementation separately |

```mermaid
flowchart LR
    A[1: Current reference] --> B[2: Shortlist]
    B --> C[3: Visual proofs]
    C --> D[4: Checks and costs]
    D --> E[5: Decision and handoff]
    C -->|Needs revision| B
    D -->|Does not fit| C
```

Stop at each review checkpoint and update the tracker with actual artifacts and
findings. A rejected candidate or a documented lack of usable free layers is a
valid research result; it is not permission to use paid assets or silently
replace the game's art style.

### Phase 1: baseline in more detail

1. Inventory the current source sheets, generated outputs and available local
   source licence files. Record hashes/dimensions for comparison.
2. Make a small reference/contact sheet for the four existing characters in all
   directions, at native size and the game's display scale.
3. Document frame order, counts, timing, feet anchor and ring/name alignment.
4. Map the existing identity path: Settings → profile → presence → avatar, plus
   the saved offline copy. Describe where later creator/wardrobe work needs changes.
5. Add a capability map for body, skin, face, hair, details, clothing and
   accessories: currently supported, potentially supported, or missing artwork.
   Record genuine local pose coverage rather than assuming every source has it.
6. Produce an M1 checklist before scouting or changing the generator.

No generator modification, production UI, database write or source-asset
replacement is required to finish this phase.

### Evidence required in Phase 2

Aim for a small, useful shortlist, ideally three to five candidates/routes.
Availability is not assumed. For each, record:

- Creator, official source URL, source version and verification date.
- The exact licence evidence for the downloaded files and any individual layers;
  attribution, modification and redistribution requirements or restrictions.
- Native frame size, perspective, directions, idle/run coverage and alignment.
- Which choices are genuinely separate pieces versus recolours or fixed presets.
- Range and readability of body silhouettes, skin palettes, face/hair options
  and optional details; which pieces work with which bases.
- Show unsupported creator controls explicitly, including any face sliders or
  body proportions that would require new drawings or renderer changes.
- Missing artwork and preparation effort; compatibility with later poses.
- Screenshot/contact sheet, acceptance/rejection reason and any unresolved terms.

Unclear permissions or missing essential frames cannot pass the shortlist gate
without being resolved. Research should use current primary sources; this plan
does not endorse an external pack before that verification.

### Prototype boundary in Phase 3

Keep raw downloads in ignored `art/raw/wardrobe-spike/`. Put reproducible
prototype code/manifests in a clearly separate location such as
`frontend/art/wardrobe-spike/`, with reviewed preview artifacts under
`docs/issue-5/`. Final file locations can be refined once the candidates are known.
Only commit source/derived images when the verified terms allow it.

Do not replace the current generator outputs or register experimental choices
in the production picker. Use deterministic sample looks rather than thousands
of generated combinations. If rescaling or adapting a candidate damages the
style or movement, show that evidence rather than concealing it.

Include the same person in multiple outfits and the same outfit on different
supported person presets. Show facial/hair details at native and game scale,
not only enlarged artwork. Review front/side/back views in motion. If matching
body/face options do not exist, label that gap and revisit scope before M3 passes.

### Verification in Phase 4

- Every eligible sample covers idle/run in all four directions. Preserve frame
  order, transparency, dimensions, feet position and shading.
- Recolour tests prove that masked areas change and unrelated pixels do not.
- Layer proofs check alignment and front/side/back drawing order, including
  hair/accessories and clothing overlaps.
- Check supported base/piece combinations and deliberately invalid combinations,
  including missing/unknown choices. Verify skin, face and hair remain unchanged
  when only the outfit changes, and vice versa for isolated person edits.
- Confirm body presets preserve feet alignment and movement geometry; inspect
  headwear, face details, name/ring position and room-depth/clipping behaviour.
- Cover each selected piece/base and known overlap risk with a bounded sample
  matrix; explain uncovered combinations instead of claiming exhaustive testing
  of every possible character.
- Re-running the recipe produces the same output from the same source/version.
- Compare total bytes, raw pixel-memory estimates, preparation time and cache
  behaviour for repeated and changing looks. Measure browser behaviour only if
  a browser check is approved; do not claim physical iPhone results from a desktop.
- Keep `char_01`–`char_04`, their current files and fallback behaviour intact.
  Production defaults must remain unchanged throughout this spike.

Add meaningful tests for prototype transformations and compatibility boundaries
when that code exists. A docs-only checkpoint needs document/link checks rather
than a new test suite that merely repeats the plan.

## Final end product

- A candidate/rights matrix with images, creator capabilities and rejection reasons.
- Reproducible visual proofs, or an explicit explanation of why a candidate
  cannot produce a valid proof.
- A measured comparison and a decision record: chosen route, limits and why.
- A creator/wardrobe handoff covering supported person and outfit choices,
  visible limits, preparation/cache approach, compatible combinations, legacy
  presets, future persistence/presence/offline work, UI scope and tests.
- A reviewed issue split: #6 preset expansion, #13 wardrobe implementation and
  either an agreed expansion of #13 or a separate creator follow-up. Genuine
  action poses remain coordinated with #21/#61. No automatic follow-up work.
- Effort estimates by workstream, made after the proofs, with uncertainties
  called out. No invented delivery dates before the artwork is understood.
- `docs/ASSETS.md` updated if a source is adopted; relevant project/guide notes
  updated if needed without presenting prototype choices as shipped features.

Future production work will need to validate saved appearance IDs, migrate old
profiles safely, synchronise the partner and support old/offline clients.
Those are production design inputs, not database/API changes delivered by #5.

## Tracker

- [x] Create and select a feature branch directly from latest main.
- [x] Inspect the existing character pipeline and create this plan.
- [x] Expand the plan to include a character creator and separate person/outfit choices.
- [x] User authorized Phase 1 and then Phase 2 scouting.
- [x] Track detailed face/body sliders separately in issue #63.
- [x] Phase 1: baseline reference, creator capability map and compatibility checklist prepared.
- [ ] M1: user visual acceptance of baseline and compatibility requirements.
- [x] Phase 2 scouting: current primary sources, five candidates and free-tier gaps recorded.
- [x] User selected Ordinary Bumblebee and authorized its Phase 2 archive audit.
- [x] Phase 2: verified chosen archive, CC0 notice, core coverage and capability gaps.
- [x] M2: user authorized the 32x32/four-frame Phase 3 proof scope.
- [x] Phase 3: eight layered looks, outfit independence, animation and room comparisons prepared.
- [x] Phase 3: four Chromium and four WebKit checks pass; owned services stopped.
- [ ] M3: user visual review, including native size, timing and name spacing.
- [x] User authorized Phase 4 and pushing the Phase 3 checkpoint.
- [x] Phase 4 offline regressions, broad source coverage and preparation measurements.
- [x] Phase 4 temporary browser/resource checks: seven pass per engine; services stopped.
- [x] M4: user authorized Phase 5 after technical/resource results; visual choices remain open.
- [x] Phase 5: recommendation, production issue split, estimates and implementation handoff prepared.
- [ ] M5: final visual choices, recommendation and production handoff accepted by review.
- [x] User requested the single #5 PR and approved temporary full-gate services.
- Full local gate and publication: final exact-commit receipt/results belong in
  the PR description, as recorded in the [handoff](ISSUE_5_PR_HANDOFF.md).

Keep future results in this file or linked phase evidence. Distinguish proposed,
implemented, measured, user-reviewed and physically tested outcomes.

## Resource and publication rules

Default to inspecting files and producing small offline artifacts. No servers,
Docker containers or browser previews were started for this plan. Ask before
starting a preview/server/browser job, any resource-heavy verification, or the
full pre-PR gate. Stop owned services afterward and give an exact shutdown
command if a future interactive preview is approved and left running.

The standing rule still requires the full `scripts/pre-pr.sh` gate (Windows:
`backend\.venv\Scripts\python.exe scripts/pre_pr.py`) before opening a PR;
the fast subset does not qualify. Hosted Actions stays disabled. Do not buy
assets, enable paid services, deploy, apply hosted SQL or start #13 automatically.
