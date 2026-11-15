# Assets and licences

Record every pack here before using it. Raw packs live in `art/raw/` (git-ignored).
Current shipped files are listed below.

## Issue #21: approved production sit/sleep artwork

The user approved the Phase 2 proof on 2026-11-12. Its unchanged sit/sleep,
entry and exit pixels now ship in `assets/characters/poses/v1/atlas.png`, with
296 deduplicated 48×48 cells and a 768×912 base texture (2,801,664 RGBA bytes,
before renderer overhead). The ordinary eight idle/run sheets are unchanged.
`frontend/art/character-poses.json` records the approved input and output hashes.
`package_character_poses.py` reads only committed approved proof outputs,
refuses modified proof hashes, and removes proof-only idle/run cells. It needs
no raw archive or download. `npm.cmd run art:poses -- --check` verifies outputs.
Generated character sequences and explicit furniture-view metadata ship under
`src/game/`; the runtime never loads the review gallery or raw source packs.

Existing LimeZu non-commercial restrictions and Bumblebee CC0 terms still
apply. The new atlas includes its own NOTICE; furniture keeps its current
credits. No new art pack, external editor, plugin or sound is introduced.
Earlier sections below describe historical research checkpoints.

## Issue #21 Phase 2: both existing styles / new pose candidates

[Phase 2 evidence](ISSUE_21_PHASE_2_ART_PROOF.md) records the expanded eight-look
proof. LimeZu source sitting frames and earlier lying-body candidates retain the
existing non-commercial licence; new crouch/partial-recline recipes are derivatives
under the same restrictions. Bumblebee candidates retain CC0 source provenance.
The original selected body/eyes/clothes/shoes/hair rows are reconstructed from
pinned source layers and checked against the shipped Idle frames in all directions.
New seated knees/folded garments, lying bodies, closed eyes and transitional limbs
are drawn by [native-pixel recipes](../frontend/scripts/pose_style_art.py), retaining
source heads/hair, palettes and scale. No whole standing bitmap is rotated/scaled.

[Packaging](../frontend/scripts/build_pose_style_proof.py) and
[the evidence manifest](issue-21/phase-2/evidence.json) pin the source mapping,
inputs, outputs, frame origins and opaque bounds. Identical cells share atlas
slots. Everything remains review-only under `docs/issue-21/phase-2/`; no runtime
asset or new catalogue capability is adopted, and no new art source/editor/plugin
is installed. Copy generated files before editing; keep recipes/editor sources.

## Issue #21 Phase 1: internal sitting/sleeping research

[Audit and source fingerprints](ISSUE_21_PHASE_1_AUDIT.md) and
[offline review artifacts](issue-21/phase-1/index.html) reuse current character
and furniture sources. No new pack, production atlas, catalogue capability,
hand-drawn action or editor extension is adopted at this checkpoint.

- **LimeZu Modern Interiors Free v2.2:** inspected the ignored archive already
  recorded below. Processed `sit`, `sit2`, `sit3` review composites for Luke,
  Max, Chloe and Ella use the same palette substitutions as `make_characters.py`.
  Compatibility was checked against eight shipped idle/run sheets pixel for pixel.
  Existing [non-commercial edit permission](issue-2/licenses/limezu-free.txt)
  still applies; original packs remain ignored. Wide sitting cells are 32x32;
  `sit3` cells are 16x32. Source grouping/furniture anchors need visual review.
- **Ordinary Bumblebee:** existing CC0 archive; body-only composites inspect all
  eight source actions/four facings. No dedicated sit/sleep action is present.
  Keep its [embedded notice](issue-5/bumblebee/License_CC0.txt). Existing composed
  Ari/Bea/Kai/Noor sheets supply unchanged character references.
- **Furniture:** contact sheets crop all current supported views from already
  prepared interiors/furniture/facings atlases. Existing author credits and
  restrictions below remain; this is internal review, not a standalone art pack.
- **Review tooling/diagrams:** authored in this repo. Blank transparent Luke/Ari
  sheets, reference strips, palettes and guides help draw later poses in the same
  style; they are not completed animation. Copy before editing generated outputs.

The generator and [evidence manifest](issue-21/phase-1/evidence.json) pin archive,
source, licence, input and output hashes. The [drawing guide](ISSUE_21_DRAWING_GUIDE.md)
records the workflow and editor options. Nothing under this review directory is
loaded by the production app.

### Issue #21 rotation and paired-furniture follow-up

The [expanded visual review](ISSUE_21_ROTATION_REVIEW.md) reuses the same source
sit/sit2/sit3 cells for four LimeZu looks, placing them on every reviewed logical
seat view. It adds 16 original **pixel-recipe lying-body candidates** (compact/full,
two held frames, four looks), retaining source heads/palettes and redrawing torso,
resting arms, legs, feet and eye treatment. These are LimeZu-derived non-commercial
review art, not unrestricted standalone originals or adopted runtime animations.

[Builder/drawing recipe](../frontend/scripts/build_furniture_pose_review.py),
[explicit eligibility/anchor/foreground recipe](../frontend/art/furniture-interaction-review.json)
and [pinned evidence](issue-21/rotation-review/evidence.json) retain provenance.
Foreground review crops reuse each item's existing backrest/cushion/bedding pixels;
they are explicitly listed per view, not automatic masks for arbitrary furniture.
The review atlas, contact sheets and GIF are generated outputs; preserve edits
outside the generated folder. Raw archives stay ignored; no new source pack,
purchase, Bumblebee pose or production asset adoption is claimed.

## Issue #6: four prepared character presets

Ari (`char_05`), Bea (`char_06`), Kai (`char_07`) and Noor (`char_08`) reuse
Ordinary Bumblebee's free CC0 Customizable Character Pack. These are the exact
prepared `ari-everyday`, `bea`, `kai` and `noor` PNG pairs from research PR #68,
commit `e3d177b826a76acba6c00c7847c95c33e2b71b5c`. The user authorized this
production integration while that research PR was still open; it was not merged
as part of #6. No new scouting, drawing, resizing or layer compositing occurs.

[Pinned provenance](../frontend/art/character-presets.json) retains archive and
composition-recipe hashes, selected person/outfit rows, layer order, individual
PNG hashes and all native frame bounds. The eight selected source PNGs remain
at their original research paths. The pack's embedded CC0 notice is retained
verbatim in [the licence file](issue-5/bumblebee/License_CC0.txt).
The production [notice](../frontend/public/assets/characters/bumblebee/v1/NOTICE.txt)
is available from Settings and included in the offline cache.

From `frontend/`, in the existing pinned Pillow environment, run
`npm run art:characters` to package the approved sources, or append `-- --check`
to verify. `npm run test:art` verifies pinned inputs, all frames and exact
packaged outputs; it does not require raw downloads. `POCKET_ART_PYTHON` selects
the art interpreter (`art/raw/.venv-art/Scripts/python.exe` on this workspace).
The original layer exporter remains in the pinned research commit; this small
packager copies already-composed sheets byte for byte and generates the preset
registry. Do not repurpose existing IDs when extending the catalogue.

Native cells are 32x32, four frames per direction, right/up/left/down, with
4 FPS idle and 8 FPS run. Existing LimeZu sheets and IDs are unchanged. All eight
characters share bottom-centre feet, tile movement/collision and depth rules;
new labels sit four world pixels higher for head clearance. No action-pose art
or runtime wardrobe is claimed. Sixteen loaded character sheets total 896 KiB
of base RGBA pixel storage; this is not a measurement of GPU or browser memory.

## Issue #5 Phase 1: existing character references

[Baseline evidence](ISSUE_5_PHASE_1_BASELINE.md) and the review images under
`docs/issue-5/` inventory the existing LimeZu character art. These are internal
review composites of the eight already-shipped sheets, not new game assets or
a new source adoption. Embedded licence matches the retained
[non-commercial permission record](issue-2/licenses/limezu-free.txt).
The ignored existing v2.2 ZIP contains sitting/phone sheets as well as idle/run;
their gameplay compatibility has not been established. Detailed sliders are
tracked separately in [#63](https://github.com/suryaansh2002/pocket-home/issues/63).
No source pack or unused raw sprites are committed by this checkpoint.

[Phase 2 scouting](ISSUE_5_PHASE_2_SCOUTING.md) links five candidate sources and
records free-tier limitations. An unchanged promotional preview from Ordinary
Bumblebee's creator page is retained under `docs/issue-5/scouting/`, covered by
the page's explicit CC0 declaration. Its source URL/hash is in the evidence JSON.
Other new previews/raw pages remain ignored research inputs. The user selected
Ordinary Bumblebee for Phase 2 inspection; the
[archive audit](ISSUE_5_PHASE_2_BUMBLEBEE.md) retains its
[embedded CC0 notice](issue-5/bumblebee/License_CC0.txt), exact archive/layer
fingerprints and derived source-reference contact sheets. The original free ZIP
stays ignored. This confirms the chosen research input, not production adoption:
no new character picker entry, runtime sheet or renderer change is introduced.

[Phase 3 proofs](ISSUE_5_PHASE_3_PROOFS.md) combine selected native CC0 layers into
16 review-only idle/run sheets (eight samples), without recolouring, cropping
the native cells or modifying source drawings. Recipes and output fingerprints
are under `frontend/art/wardrobe-spike/`; no samples are registered for gameplay
or imported by the product entry. Offline comparisons and renderer screenshots
under `docs/issue-5/proofs/` also show existing room/legacy artwork under its
existing private-project permission records. These combined references are not
a redistributable asset pack. Original CC0 provenance/notice stays linked above;
the source hair discrepancy is retained and optional unreviewed actions excluded.

[Phase 5 decision record](ISSUE_5_PHASE_5_RECOMMENDATION.md) recommends Ordinary
Bumblebee's CC0 layers for a future basic creator/wardrobe, conditional on final
native-style/size/timing review. Research use is adopted and documented above;
production adoption is still proposed. Keep the existing LimeZu character IDs
and source permission. The proposed first production catalogue excludes the
unreviewed Run/Front hair-row-6 variant and optional action gaps. Future #13 work
must export and register reviewed core variants with their pinned provenance;
this recommendation adds no shipped assets or paid sources.

## Issue #3 Phase 4: registered native sofa views

The two accepted rose/grey cosy sofas now have their six nonzero native views
registered in a separate atlas. Source is the pinned Bitglow LRK v1.1 pack,
covered by the existing [permission record](issue-2/licenses/bitglow.txt).
`frontend/art/furniture-facings.json` records exact crops and fingerprints;
[generated metadata](../frontend/src/game/furnitureFacings.generated.json) pins
the atlas hash. The [facing notice](../frontend/public/assets/rooms/FACINGS_NOTICE.txt)
is included in the PWA cache. No new source, colour edit or bitmap rotation is
introduced. Original base sprites, catalogue IDs/prices and the 113-frame atlas
remain unchanged. Other scouted views are not registered by this phase.

Reproduce/verify with `npm run art:facings` / `-- --check` in the documented pinned
art environment. See [Phase 4 evidence](ISSUE_3_PHASE_4_SCENE.md) for real renderer
proof and remaining UI/save work. Registration does not enable house rotation.

## Issue #3 Phase 3: adopted original audio

`frontend/public/assets/audio/` contains **35 original Pocket Home cues**,
520,928 bytes total, selected from the accepted audition direction. These cover
existing effects plus the upcoming furniture, game, pet and walking actions.
No Aj_ or Kenney pack audio is installed in this production selection.

The [notice](../frontend/public/assets/audio/NOTICE.txt) and
[manifest](../frontend/public/assets/audio/manifest.json) record reproduction,
SHA-256 hashes and measured levels. Selection is in `src/lib/audioClips.ts`;
`npm run audio:sync` reproduces mono 24 kHz PCM16 WAVs from the original review
recipes, with RMS balancing and a 0.72 peak limit. `npm run audio:check` verifies
bytes/manifest without playing anything. These are game assets; the full
90-choice audition and external review inputs stay outside the app/PWA cache.
Runtime device-rate resampling peaks are normalized back to the mix ceiling.

Existing call sites use the shared engine and adopted assets when cached, with
the preserved oscillator recipes as immediate fallback. New action ownership
and walking callers remain later phases. See [Phase 3 evidence](ISSUE_3_PHASE_3_AUDIO.md).

## Issue #3 Phase 1: native-facing and sound review

The [Phase 1 evidence](ISSUE_3_PHASE_1_FOUNDATION.md) proposes four native views
for the existing rose/grey cosy sofas from the already-recorded Bitglow pack.
The [review manifest](issue-3/facing-candidates.json) pins source/crops and links
the existing permission record. These review images do not add production shop
entries or replace the current atlas. The user accepted the two sofa sets on
2026-11-04; production registration comes in later implementation phases.

The existing seven synthesized effects were moved unchanged to
`frontend/src/lib/soundPalette.ts`. Sixteen additional candidate recipes were
authored for Pocket Home on 2026-11-03 using oscillators. On 2026-11-04 the user
requested louder/distinct options and pet/movement/interaction variety.
[Review 2](ISSUE_3_AUDIO_REVIEW_2.md) adds 42 original procedural options, using
noise textures, pitch sweeps and musical cues, plus three Aj_ CC0 alternatives.
There are 69 balanced review WAVs including previous references and a speaker
test; these are not production downloads or newly wired game interactions.

[Additional scouting](ISSUE_3_SCOUTING.md) checks 11 more existing Bitglow item
types (26 native drawings including unchanged bases), without replacing item
IDs/prices or registering unreviewed facings. Two modular LimeZu sofa strips
remain unverified and are excluded. The full 150-item coverage CSV records gaps.
**Adopted for production (issue #90, 2026-11-11):** the 15 additional native views of those 11 scouted items
(four-direction dining chairs, a second orientation for the oak and rustic dining tables, and a rear view for the
three oak bookshelves, the cream display cabinet, the cookbook hutch and the two writing desks) are now exported by
the existing facings pipeline from the same pinned Bitglow kitchen archive (`bitglow-kitchen.zip`, SHA-256
`d3ac2b71…f42`) into `facings.png`, with exactly the crops recorded in
[the scouting manifest](issue-3/scout-facing-candidates.json). They are native crops only, no turned or
recoloured bitmaps, so the existing Bitglow permission record and notice cover them unchanged. Beds, other sofas
and the rest still have no verified extra views (see the [coverage CSV](issue-3/facing-coverage.csv)).

**Deliberate exception: turned pictures for flat or plan-view art (issue #90, owner decision 2026-11-11).** Issues
#3 and #10 prefer genuine alternate views over transformed bitmaps. For two kinds of piece a turned picture is
still a true view, because the art is drawn flat or from directly above: **every rug and mat (14)** and the **two
cosy armchairs**. They are exported by the same pipeline with an exact clockwise quarter turn (`rotate` in
`frontend/art/furniture-facings.json`: pixels are moved, never resampled or recoloured), taken from the committed
atlas and the committed LimeZu sheet, so their original creators' notices carry over (Bitglow and LimeZu, with the
"changes" line saying so). A rug turns once to its other orientation; an armchair turns to its right and left
sides. Tables, shelves, wardrobes and the like are drawn straight on, so turning them looks wrong; they must
keep waiting for genuine native views, and a unit test limits turned pictures to this list. If better native views
for these pieces turn up (#10), they replace the turned ones.

**Second exception: the eight beds (issue #108, owner decision 2026-11-13: "all of the stuff should be
rotatable").** No art pack we have contains a side view of a bed, and the user asked for beds to turn. The five
LimeZu beds (Cozy, Cream, Red daybed, Tall cream, Tall blue) are drawn from above, and the three Bitglow beds
(Blue and Olive double, Grey single) are seen from the foot with the head at the top; a quarter turn of either reads
as the same bed with its head to the right or left (checked in
[the turned-bed preview](issue-108/turned-beds.png)). They use the same exact quarter turn as the rugs (`rotate`
in `frontend/art/furniture-facings.json`: pixels are moved, never resampled or recoloured), taken from the
committed LimeZu sheet (`existing`) and the committed room atlas, so the LimeZu and Bitglow notices carry over
unchanged. The turned armchairs now also have sitting spots. If genuine side views turn up (#10), they replace
the turned ones. Sleeping and sitting spots for the turned views are derived by the same quarter turn from the
approved front views (`TURNED_BEDS` in `frontend/scripts/package_character_poses.py`), and the lying figure is
turned about its head with them; the armchairs' seat and arm positions are placed by hand on the turned picture.

The user-approved 69-clip direction is expanded to 90 review choices with
17 Kenney alternatives and four original pat/ball-play cues.

| Audio review source | Author | Permission / modifications |
| --- | --- | --- |
| [Bird/cricket/frog/mosquito sounds](https://opengameart.org/content/birdcricketfrog-and-mosquito-sounds) | Aj_ | Creator submission identifies CC0 and as3sfxr synthesis. Three original WAVs retained under `frontend/art/audio-review/`; [source hashes and review changes](../frontend/art/audio-review/README.md). Preview downmix/resampling and level balancing; not installed in the app. |
| [Interface Sounds](https://opengameart.org/content/interface-sounds) / [50 RPG sound effects](https://opengameart.org/content/50-rpg-sound-effects) | Kenney | Creator-published CC0 packs; embedded grants retained. 17 selected OGG inputs decoded/downmixed/resampled to PCM16 for review. Per-file author/source/OGG/derived hashes and tooling versions in `frontend/art/audio-review/`; no production installation. |

## Issue #2 artwork (2026-11-03; Phase 3 catalogue integration)

[Phase 1 review](ISSUE_2_PHASE_1_ASSET_REVIEW.md) contains the illustrated shortlist,
proposed prices/crops and source decisions. [The manifest](issue-2/manifest.json)
records source archive hashes and licence evidence. The user selected all 113
additions (13 baseline and 100 expanded) and approved Phase 2; Phase 1 is committed
as `8b91e68`. The [expanded review](issue-2/EXPANDED_REVIEW.md) includes Biruk Okami,
Antea and FrozenTaurus. Permissions, credits and fingerprints are recorded.

Phase 2 prepares 111 pictures in `frontend/public/assets/rooms/furniture.png`
(512 x 480, native pixels) and two references to the unchanged LimeZu sheet.
`frontend/src/game/roomArt.generated.json` records frames; the reproducible recipe
is `frontend/art/room-furniture.json`. See
[tool instructions](../frontend/art/README.md) and
[verification](ISSUE_2_PHASE_2_PREPARATION.md). About links the creators and the
PWA-cached `frontend/public/assets/rooms/NOTICE.txt`, including CC BY attribution
and modification records. Chromium/WebKit rendering proof passes; screenshots
are linked in the verification document.
Phase 3 adds all 113 selections to the shop catalogue using the prepared image
lookup. During latest-main integration, ten new mat/wall prices were raised to
its existing 25-coin minimum; see [the PR handoff](ISSUE_2_PR_HANDOFF.md). See [catalogue evidence](ISSUE_2_PHASE_3_CATALOGUE.md)
for four footprint corrections and purchase checks. No new free starter grants
are added; existing catalogue entries and room expansion prices are unchanged.

[Phase 4 acceptance](ISSUE_2_PHASE_4_ACCEPTANCE.md) includes four furnished
illustrations, all 113 runtime shop icons, production offline screenshots and
the verification results. Their per-room theme pairings are illustrative (#7);
physical iPhone review remains unperformed.

| Selected additional source | Author | Permission record | Selected use |
| --- | --- | --- | --- |
| [Free Bathroom Demo](https://biruk-okami.itch.io/pixel-bathroom-pack-free-demo) | Biruk Okami | [Creator-page grant](issue-2/licenses/biruk-bathroom.md); personal/commercial project use permitted, no standalone redistribution; ZIP contains a PNG only | Eight alternate bathroom pieces |
| [Free Office Furniture](https://stcrbcn.itch.io/furniture-office-set) | Antea | [CC BY 4.0 record](issue-2/licenses/antea-office.md); creator page links the licence, attribution required; ZIP contains PNGs without a licence text file | Office furniture, cooler and coffee-machine component |
| [FrozenTaurus furniture](https://luizatorello.itch.io/frozentauruss-furniture-pack) | FrozenTaurus / LuizaTorello | [Creator-page grant](issue-2/licenses/frozentaurus.md); free use with creator credit; original download is one PNG | Microwave/blender pictures combined with counters in prepared sprites |

| Source | Author | Source page | Actual downloaded licence | Use |
| --- | --- | --- | --- | --- |
| Pixel Interior free kitchen, bathroom and bedroom packs | Bitglow | [Kitchen](https://bitglow.itch.io/pixelinterior-livingroomkitchen), [bathroom](https://bitglow.itch.io/pixelinterior-bathroom), [bedroom](https://bitglow.itch.io/pixelinterior-bedroom) | [Custom Bitglow Asset License](issue-2/licenses/bitglow.txt); project use/modification permitted; no standalone redistribution or sharing outside the project team; credit appreciated | Baseline and expanded selections integrated through the prepared atlas |
| Modern Interiors Free v2.2 | LimeZu | [Creator page](https://limezu.itch.io/moderninteriors) | [Free licence](issue-2/licenses/limezu-free.txt) rechecked; non-commercial use/edits only; original PNGs byte-match shipped interiors/room builder | Retain current assets and prepare two additional study frame references |
| Roguelike Indoors and Roguelike/RPG | Kenney Vleugels; RPG pack also credits Lynn Evers | [Indoors](https://kenney.nl/assets/roguelike-indoors), [RPG](https://kenney.nl/assets/roguelike-rpg-pack) | Included CC0 files checked: [Indoors](issue-2/licenses/kenney-indoors.txt), [RPG](issue-2/licenses/kenney-rpg.txt) | Fallback only; no production use in #2 proposed |

The older download notes below are historical; research archives are now present
locally under `art/raw/issue-2-research/`, and are not committed. Normal builds use
the committed processed images.

## Downloaded (CC0)
| Pack | Author | URL | Licence | Credit | Used so far |
|---|---|---|---|---|---|
| Roguelike Indoor pack (~480 16x16 sprites) | Kenney | https://opengameart.org/content/roguelike-indoor-pack | CC0 | optional | none |
| Roguelike/RPG pack (1,700+ 16x16 tiles) | Kenney | https://opengameart.org/content/roguelikerpg-pack | CC0 | optional | none |
| [Free Sample] 16x16 Pixel Forest Animal Pack, top-down | inkBubi | https://opengameart.org/node/185579 | CC0 (license.txt in pack) | optional | none |

The free forest animal sample contains only 4 animals: fox, frog, owl, squirrel (idle and run, 4 directions, per-frame PNGs plus a sheet). Fox and frog match our species list.

## itch.io (not downloaded; needs a manual click)
### LimeZu Modern Interiors [16x16] - https://limezu.itch.io/moderninteriors
**Downloaded:** free v2.2 in `art/raw/limezu-modern-interiors-free/` (about 1% of the full pack: Interiors_free and Room_Builder_free sheets in 16/32/48px, characters Adam, Alex, Amelia, Bob with idle/run/sit/phone sheets). Its LICENSE.txt: **non-commercial use only; editing allowed for non-commercial use; no commercial use, no reselling.** Fine for this private project; do not make it public/commercial with this version.
- Free version: roughly 3% of the pack (9 floors, 8 wallpapers, generic interiors, 4 characters); the page's licence text for it is private/testing use only (per the spec; the page text I fetched only spells out the complete-version licence).
- Complete version (pay at least $1.50, verify): use in commercial or non-commercial projects, edit allowed, **no reselling or redistribution**, **credit required** linking to the itch page.
- Style: warm, detailed 16x16 interiors, rich furniture, a modular character generator (100+ outfits, 200 hairstyles). Best match for the Peeps-like mood.
- Action: see checklist below.

### Pet packs
Per the updated spec (18.3), pets come only from inkBubi's CC0 sample (above). The itch.io animal packs (seethingswarm series, paid, probably side-view) are **not used**. Purrfectly Free Pixel Cats has no licence text on its page, so it is also not used.

## Pet species plan (from the inkBubi sample)
The sample contains **5 animals**: **doe** (deer), **fox**, **frog**, **owl**, **squirrel** (the folder is spelled `squirle`). Each has idle and run, 4 directions, 4 frames, with per-animal frame sizes (sheets from 192x63 to 328x132) and a `durations.txt` (idle 300ms/frame, run 150ms/frame).

Colour variants are extra `pet_species` rows made by a palette-swap script (CC0 allows modification; to be written in Phase 5 so it can be re-run). Proposed weights, 100 total:

| Rarity | Species rows (weight) | Total |
|---|---|---|
| common | dog 22, fox 16, squirrel 12, frog 10, doe 10 | 70 |
| uncommon | owl 10, fox_snow 5, frog_blue 5, squirrel_grey 5 | 25 |
| rare | doe_golden 2, owl_midnight 2, fox_shadow 1 | 5 |

Rows whose sprite does not exist yet must not be hatchable. The **dog** is original art made for this project (not from any pack, so no licence to track): its generator and sheet are in `art/original/dog/` and `frontend/scripts/process_pets.py` copies the sheet in (migration `0009_dog.sql` adds it as the most common pet). There is no cat, bunny, panda, slime or axolotl; slimes and eggs get code-drawn placeholders. The earlier spec species list (kitten, puppy, bunny...) is replaced by this one.

## Manual checklist
1. LimeZu free: open https://limezu.itch.io/moderninteriors, click Download Now on the free version, save the zip's contents to `art/raw/limezu-modern-interiors-free/`. Buy the full version before the first public deploy.

## Memory match cards
The eight card pictures (heart, star, moon, sun, leaf, drop, bolt, mushroom) are **original 8x8 pixel art made for this project**, drawn as pixel strings in `frontend/src/features/games/MemoryMatch.tsx` and coloured with the theme tokens. No pack, so no licence to track.

## Tic-tac-toe marks
The X and O are **original 8x8 pixel art made for this project**, drawn as pixel strings in `frontend/src/features/games/TicTacToe.tsx`. No licence to track.

## Word guess word lists
Two lists, both built by `frontend/scripts/make_words.py` and kept out of the app's first load:
- **Answers** (`backend/supabase/data/word_answers.txt`, 672 common five-letter words): hand-curated for this project. Copied into migration 0019; a test keeps the two identical. The list lives only in the database, never in the client.
- **Valid guesses** (`frontend/src/data/validWords.ts`, about 14,000 words): five-letter words from Webster's Second International (`web2`, public domain per its distribution README), plus regular inflections, the answers, and a short list of modern words (email, emoji, sushi and similar).

## Fonts
Pixelify Sans (OFL) and Inter (OFL), self-hosted via @fontsource.

## Files in use (frontend/public/assets/limezu)
- `room_builder.png` (LimeZu Room_Builder_free_16x16): wall and floor tiles.
- `characters/{GuyBlonde,GuyBrunette,GirlBlonde,GirlBrunette}_{idle_anim,run}.png`: the LimeZu free characters Alex, Bob and Amelia with the hair recoloured (and a blue top on the brunette girl) by `frontend/scripts/make_characters.py`; editing is allowed for non-commercial use. Adam is no longer offered.
Copied by `frontend/scripts/process_art.py`. Licence: non-commercial only.

## Pets in use (frontend/public/assets/pets)
inkBubi sample (CC0): doe, fox, frog, owl, squirrel, rebuilt as sheets by `frontend/scripts/process_pets.py` (eight rows from the art, plus two derived rows below). Colour variants (fox_snow, frog_blue, squirrel_grey, doe_golden, owl_midnight, fox_shadow) are palette swaps of those (CC0 permits modification). Eggs are an emoji placeholder; no slime yet.

### Play ball (issue #60, 2026-11-05)

The 10x10 pixel ball is an original code drawing in
`frontend/src/game/entities/petBall.ts`, generated once per game texture manager.
It replaces the platform-dependent tennis emoji. The pattern uses Phaser's
built-in Arne16 palette (from the existing MIT-licensed Phaser dependency): dark
outline, lime/yellow fill and a white seam. No new third-party image, download or
paid asset is used. A tinted copy supplies the shadow. Flight and cleanup live
in `PetsLayer`; reduced motion shows the same drawing without the flight.

The small-animation follow-up reuses this ball for the local ready cue and adds
an original 5x5 catch sparkle, also generated in `petBall.ts` with Phaser's
existing palette. Pat facing/nods reuse directional idle frames. Feeding reuses
the existing catalogue food icon and pet portrait; no new animal/character
frames are claimed. Larger dedicated artwork is deferred to issue #61.

### Pet behaviours (issue #16)
Every species sheet has ten rows of four frames: idle and run in four directions (from the art), then `sleep` and `play`. The last two are **derived by `process_pets.py` from the existing frames, with no new third-party art**, so they carry the same licence as their source (CC0 for the inkBubi animals, none needed for the original dog):

| Behaviour | Species | How the frames are made |
|---|---|---|
| Idle, run | all 12 | The pack art (dog: original art) |
| Sleep | all 12 | The side-on idle pose pressed low and breathing (height 68% to 74%), drawn facing left and flipped for right |
| Play | all 12 | The front idle pose bouncing and turning: normal, squashed, mirrored, mirrored and squashed |

Colour variants get the same rows by the usual palette swap. Eating is not animated (feeding stays in the pet sheet).

### Issue #22 Phase 1 candidates (not shipped)

[Offline review and provenance](ISSUE_22_PHASE_1_REVIEW.md), with the generated
gallery under `docs/issue-22/phase-1/`. No public/runtime assets are changed yet.

- Existing Cream/Blue lamps and fireplace: committed LimeZu interior crops,
  retaining the existing non-commercial licence. The extinguished firebox and
  glow/flame overlays are review-only derivatives, leaving source pixels intact.
- Four additional lamp crops: prepared Bitglow kitchen decoration artwork,
  retaining the custom terms in `issue-2/licenses/bitglow.txt` and original room
  recipe attribution. No new source download or permission claim.
- TV, record player, piano, three channel loops, hints and light/flame overlays:
  original project code drawings in `frontend/scripts/build_object_review.py`
  and `frontend/art/interactive-objects-review.html`; no external picture/footage.
- Calm/Playful/Evening music, three piano notes and switch cue: original note
  sequences and procedural synthesis in that generator. No recording, sample,
  soundfont, third-party composition or paid tool. WAV hashes/levels/sizes are
  in the review's `evidence.json`; these are audition candidates, not production
  audio approval or the final PWA packaging.
- Existing eight character sprites remain unchanged and retain their LimeZu
  derivative / Ordinary Bumblebee CC0 terms already recorded above.

Regenerate from the JSON/template source with the exporter and generator listed
in the review notes. Human art/listening approval remains pending.

### Issue #22 Phase 3 runtime light adoption (local review)

The six existing lamp sprites and brick fireplace keep their existing source
art/licences and footprints. `lightObjects.ts` adopts Phase 1's approved lamp
anchors, colours and radii; `ObjectEffectsLayer.ts` draws original reusable Phaser
glow, shade, extinguished-firebox/flame and nearby-hint graphics. No new source
image, download, sprite texture or runtime audio file is added. The semantic
`object.switch` cue reuses the existing quiet select sound and its existing
provenance/settings, only after a confirmed local save. TV/player/piano and the
Phase 1 music candidates are not integrated in this phase. See
[implementation and real capture evidence](ISSUE_22_PHASE_3_LIGHTS.md).

### Issue #22 Phase 4 runtime TV, player and piano (local review)

`frontend/scripts/build-object-assets.py` imports the Phase 1-approved original
code drawings/compositions from `build_object_review.py`. It exports one 22-frame
1056?44 transparent sheet at `frontend/public/assets/objects/objects.png`, frame
metadata and six original mono 16kHz WAVs at `frontend/public/assets/audio/object-*.wav`.
TV aquarium/scenery/programme frames contain no third-party footage or branding;
Calm/Playful/Evening and piano C/E/G contain no recordings, sample pack or soundfont.
No licence/source download, plugin or paid tool is added. Existing furniture and
character art/licences stay intact. Recipe hashes, PCM measurements and exact
bytes are in [runtime asset evidence](issue-22/phase-4/assets.json). Regenerate or
verify using the existing art interpreter and this script (`--check` compares all
outputs). The earlier Phase 1 audition copies remain historical review artefacts.
