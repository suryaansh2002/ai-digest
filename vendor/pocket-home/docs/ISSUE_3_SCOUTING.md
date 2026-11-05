# Issue #3: additional furniture views and action sounds

Date: 2026-11-04. Branch: `feature/3-furniture-rotation`.

The user approved the revised sound direction, requested commit/push, and asked
for additional rotation/flip artwork and more action sounds. The current Phase 1
foundation was committed/pushed first as **`ac64a6d`**. This report records the
additional research; new finds are review candidates, not production catalogue
or gameplay changes. Phase 2 has not started.

## 1. More matching drawings

![Additional native-facing candidates](issue-3/scout-facing-review.png)

Found **11 additional existing item types**, with **26 native views including
their 11 unchanged base drawings** (15 additional views). These reuse the pinned
free Bitglow LRK pack already in this project.

| Existing items | Available candidate orientations | Important limit |
| --- | --- | --- |
| Oak and cream dining chairs | Front, both sides, rear | Four genuine views; retain 1x1 footprints |
| Oak and rustic dining tables | Two native orientations | 3x2 becomes 2x3; do not claim four unique drawings |
| Wide, low and narrow oak bookcases | Front/rear | Narrow side elevations are not adopted as quarter-turn geometry |
| Cream display cabinet and cookbook hutch | Front/rear | Same footprint, preserve the current front and item identity |
| Oak and cream writing desks | Front/rear | Open/closed drawer states are not rotation |

The [manifest](issue-3/scout-facing-candidates.json) records source hashes,
exact crops, angles, current footprints and qualifications. The review generator
checks source fingerprints, non-empty/bounded crops and all 11 base drawings
against the committed production atlas. It uses native crops with nearest-neighbour
enlargement only. No turned bitmap is presented as a new native drawing.

**Flip needs no extra artwork:** the existing horizontal mirror applies to the
selected drawing. Rotation needs genuine alternate views. For symmetric objects,
several angles may look alike; missing source views are not invented from colour
variants or unrelated furniture.

Two tempting LimeZu sofa strips were kept **unverified**: the blue/cream side
regions contain modular/repeated seat sections. A complete matching facing for
the current three-tile sofa was not established. Those strips are excluded from
the usable candidate sheet and catalogue; assembling/editing them needs separate
art review. The existing Bitglow rose/grey four-view sofas remain accepted.

## 2. Full coverage, including gaps

[Coverage CSV](issue-3/facing-coverage.csv) accounts for all **150 placeable
entries** on this branch (105 floor, 14 rug, 31 wall):

| Status | Count |
| --- | ---: |
| Accepted starter sofa sets | 2 |
| Additional native candidates from this scout | 11 |
| Other floor/rug entries without a matching extra native view verified | 106 |
| Front-facing wall entries without extra views verified | 31 |

This is an evidence inventory, not a claim that every remaining item requires
four drawings. Gaps remain around beds, wardrobes, appliances, bathroom fixtures,
many decor pieces and rugs. Wall decorations need appropriate wall behaviour;
another room's unrelated sprite does not solve an owned item's missing view.

### Sources checked

- [Bitglow living/kitchen](https://bitglow.itch.io/pixelinterior-livingroomkitchen):
  best matching source for these 11 existing items. The cached project licence
  and creator page identify permitted project use; retain existing credits.
- [Bitglow bedroom](https://bitglow.itch.io/pixelinterior-bedroom): different bed
  widths/colours and open/closed wardrobe states did not supply verified turned
  versions of the current selected furniture.
- [Antea office furniture](https://stcrbcn.itch.io/furniture-office-set): existing
  CC BY source inspected; similarly named variants were not accepted as matching
  facings without enough evidence.
- [LimeZu Modern Interiors](https://limezu.itch.io/moderninteriors): existing free
  sheet inspected. The project's cached non-commercial free-version terms still
  apply. Modular sofa sections are a lead, not complete verified facing sets.
- [LUEM PICO-8 interior kit](https://luem.itch.io/pico8-interior-kit) and
  [InThePixel interior sheet](https://opengameart.org/content/interior-spritesheet-16x16-tiles):
  free CC0 sources researched, but their different models/palettes do not create
  matching reverse views of already-owned catalogue pieces. Not adopted.

No paid pack was bought, raw pack committed or existing item/price replaced.

## 3. More action sounds

The [combined preview](issue-3/sound-palette.html) now contains **90 choices**:
the accepted 69-clip review, **17 Kenney alternatives**, and **four new original
pat/ball-play cues**. The original 69 choices remain available.

| Additional sound family | Intended action / qualification |
| --- | --- |
| Back/cancel, confirmation, toggle, switch | Accepted local changes; muting must not play a toggle sound |
| Panel open/close and attention | Optional short acknowledgement, not autonomous background alerts |
| Book open/put down/close | Guide or inventory-panel alternatives; no new book mechanic |
| Cloth handling | Inventory/future wardrobe option |
| Door open/close | Room-transition alternatives, not interactive doors |
| Coin handling | Confirmed reward only, not every wallet update |
| Two foley steps | Local footstep variation; remains optional/off by default |
| Pat, toy throw, ball bounce and retrieval | Candidates for the newly merged pet interactions; one local cue per accepted action/result |

The Kenney downloads that were inaccessible on the main creator site were
available from the creator's own OpenGameArt submissions:
[Interface Sounds](https://opengameart.org/content/interface-sounds) and
[50 RPG sound effects](https://opengameart.org/content/50-rpg-sound-effects).
The ZIPs include explicit CC0 grants; both are retained with per-file authors,
archive/member/OGG hashes and conversion notes under
[`frontend/art/audio-review/`](../frontend/art/audio-review/README.md).
Only selected short inputs are committed, not entire raw packs. The importer
uses the existing soundfile/numpy installation; nothing was installed.

A few initial OGG selections failed the existing PCM audibility gate because
of their high peaks/low average level. Stronger variants were selected instead;
the gate was not lowered. The approved original palette and production engine
were not changed. The latest clip-level manifest is
[`sound-scout-levels.json`](issue-3/sound-scout-levels.json); the previous
69-clip browser/level records remain historical evidence from `ac64a6d`.

### Recent main changes considered

Read current `origin/main` at **`3b70ff7`** without merging it into this research
branch. It now includes pet pat/ball-play and photo-save flows, plus migration
`0020_pet_interactions.sql`. That informs future audio wiring:

- Pat/play sounds acknowledge accepted local interaction; best-effort pet-memory
  persistence is not a guaranteed save/reward.
- Aim previews, repeated frames, remote interpolation and passive sleeping stay
  silent. Ball arrival/bounce cues need one event owner, not sound per animation frame.
- Photo-save outcomes distinguish share handoff/download initiation from actual
  storage on disk. Cancel stays quiet; do not promise a photo was saved solely
  from opening the system sheet or clicking a download anchor.
- Integrate latest main before Phase 2 and choose the migration number then.
  `0020` is already used; do not overwrite it. No rebase, hosted SQL or service
  was started by this scouting task.

## 4. Reproduction and checks

From the repo root, using the existing Pillow 12.3.0 review environment:

```powershell
python docs/issue-3/build_scout_review.py --check
```

From `frontend/` with a supported Node version:

```powershell
npm.cmd exec -- tsx scripts/build-facing-coverage.ts --check
npm.cmd exec -- tsx scripts/build-sound-review.ts --check
npm.cmd test -- --maxWorkers=2 tests/facing-scout.test.ts tests/audio-review.test.ts tests/sound-palette.test.ts
```

The native-source proof requires the already-downloaded ignored Bitglow archive;
ordinary application builds do not. Full source conversion is optional:
`python frontend/art/audio-review/import_kenney.py` from the repo root, with the
two pinned ignored audio ZIPs and existing numpy/soundfile installation.

Actual checks: source hashes/base pixels and reproducible art sheet pass; all
150 entries are covered; all 90 WAVs pass finite/nonzero/clipping/roundtrip checks
in unit tests. Full frontend verification passed: **689 tests across 75 files**,
lint, typecheck, format check, 163-row catalogue/guide consistency and production
build. The existing large-chunk advisory is unchanged. The 69-clip native-browser run remains the previously performed
check; no new browser test service was started for the additional candidates.
Human listening/selection for new finds remains pending. No new app/database
server, container or production sound/art activation was needed.

Next: review the additional views and sound alternatives, then continue the
approved issue phases when requested. Keep this work on the same branch/PR.
