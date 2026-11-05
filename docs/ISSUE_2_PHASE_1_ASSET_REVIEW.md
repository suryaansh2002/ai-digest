# Issue #2, Phase 1: artwork shortlist

Date: 2026-11-03. Branch: `feature/2-room-art`.

**Phase 1 complete and approved.** On 2026-11-03 the user selected all 113 assets
(13 baseline plus 100 expanded options), requested commit/push and authorized
Phase 2. This document retains the research evidence and price/footprint proposals;
catalogue integration remains Phase 3.

Plan: [phases and milestones](ISSUE_2_ROOM_ART_PLAN.md).

**Expanded review:** The user liked the initial visual direction and requested
more optional coin-shop choices. [Five additional boards](issue-2/EXPANDED_REVIEW.md)
now show 100 more candidates, 20 per collection, with stable selection IDs and
proposed prices. The original 13 remain the baseline shortlist; all are optional
purchase proposals, with existing starter grants preserved. The expanded list
was selected in full by the user. Phase 2 is authorized.

The latest request added 40 options across all five collections (IDs 13-20),
including source comparisons from Biruk Okami, Antea and FrozenTaurus. Source
grants and required credits are recorded in the expanded review; these three
downloads do not contain bundled licence text files. The original 13-item
recommendation below is retained as the baseline, not the full expanded set.

## Recommendation in plain terms

Keep the existing beds, wardrobes, shelves, lamps and rugs. Add the missing
kitchen and bathroom furniture from Bitglow's free packs. Add one nightstand from
its free bedroom pack. Turn two unused pictures on the existing LimeZu sheet
into a purchasable desk and chair.

That gives us **13 new catalogue entries**, with no replacement of players'
existing items. Kenney remains a verified CC0 fallback, but its native furniture
is noticeably smaller and simpler beside the current artwork.

```mermaid
flowchart LR
    Existing["Keep existing furniture"] --> Collections["Four usable collections"]
    Bitglow["Add kitchen, bathroom and nightstand"] --> Collections
    LimeZu["Use existing desk and chair art"] --> Collections
    Collections --> Review["Review pictures, prices and footprints"]
    Review --> Next["Phase 2: prepare production images"]
```

## Look at the actual pictures

All sprites below use the same **3x nearest-neighbour scale**. There is no
independent enlargement to make a candidate look like a better match.

![Existing furniture and avatar, proposed additions and Kenney fallback at the same scale](issue-2/contact-sheet.png)

This is a source-art contact sheet, not an in-game screenshot. The broad look
and perspective are compatible in my assessment; Bitglow uses darker brown
outlines, and its fridge/cabinet are taller than many existing pieces. Phase 2
must check those differences in an actual room before final acceptance. The
study desk/chair are compact single-tile pieces, not large office furniture.

## What is already covered

| Collection | Reuse from today's catalogue | Main gap |
| --- | --- | --- |
| Kitchen | Tables, bench, stool, plants, windows | Appliances and fitted units |
| Bedroom | Four purchasable beds, wardrobe, dressers, lamps, mirrors, rugs | A small bedside unit |
| Bathroom | Mirrors and suitable existing tiles | Toilet, basin, bath and bathroom storage |
| Study | Bookshelves, lamps, globe, windows | Desk and chair entries |

No new starter furniture is granted. New items use normal shared-wallet
purchases. Items remain placeable in any room; a bedroom renamed “Study” is
enough for a study layout.

## Source and licence decisions

I downloaded the free original archives for the first four rows, opened their
licence files, and inspected the actual PNGs. Raw archives stay in ignored
`art/raw/issue-2-research/`. No source pack is being installed into the app in
this phase.

| Source | Verified evidence | Recommendation |
| --- | --- | --- |
| [LimeZu Modern Interiors free v2.2](https://limezu.itch.io/moderninteriors) | `Modern tiles_Free/LICENSE.txt`: non-commercial projects and edits permitted. The archive's interiors and room-builder images exactly match the committed files, byte for byte. [Local licence record](issue-2/licenses/limezu-free.txt). | Retain existing artwork; use two unused desk/chair crops. No paid content. |
| Bitglow free [kitchen](https://bitglow.itch.io/pixelinterior-livingroomkitchen), [bathroom](https://bitglow.itch.io/pixelinterior-bathroom), [bedroom](https://bitglow.itch.io/pixelinterior-bedroom) packs | All three archives contain an identical [custom licence](issue-2/licenses/bitglow.txt). It permits personal/commercial project use and modification. It prohibits standalone redistribution, asset-pack resale and sharing outside the project team. Credit is appreciated. | Preferred new source, subject to checkpoint approval of the visual match. Keep this private project/team scope and add credit. |
| [Kenney Roguelike Indoors](https://kenney.nl/assets/roguelike-indoors), downloaded from [Kenney's OpenGameArt upload](https://opengameart.org/content/roguelike-indoor-pack) | Included [CC0 licence](issue-2/licenses/kenney-indoors.txt), author Kenney Vleugels; 16px tiles with 1px spacing. | Verified fallback. Native scale and flatter detail are a weaker fit. Do not silently enlarge or mix it into the selected set. |
| [Kenney Roguelike/RPG](https://kenney.nl/assets/roguelike-rpg-pack), downloaded from [Kenney's OpenGameArt upload](https://opengameart.org/content/roguelikerpg-pack-1700-tiles) | Included [CC0 licence](issue-2/licenses/kenney-rpg.txt), Kenney Vleugels with Lynn Evers; 16px tiles with 1px spacing. | Keep as a fallback; no need for its broader terrain set here. |
| [reodesuxz Cozy House](https://reodesuxz.itch.io/free-pixel-top-down-cozy-house-tileset-16x16) | Creator page permits personal/commercial use and restricts file redistribution. Preview inspected; full download licence not verified. | Not selected: different visual style; no need to introduce another custom licence. No artwork from it is committed. |
| [moon_veil Tiny Rooms](https://moon-veil.itch.io/tiny-rooms-asset-pack-16x16) | Creator page offers a free sheet but does not state full reuse terms. Download licence not verified. | Not selected. Do not infer permission from “free”. |

The [LimeZu free-version announcement](https://limezu.itch.io/moderninteriors/devlog/244045/free-version-overview-18042021-update)
also identifies the non-commercial restriction. This research does not upgrade
the licence of the existing app or introduce a commercial release.

The manifest records all six downloaded archives, their original filenames,
SHA-256 hashes, licence member paths and original licence-file hashes. Licence
copies here are normalized to UTF-8/LF for reading; hashes refer to original
archive bytes, not normalized copies. Signed download links and session data
are not recorded. Every research download was free; no purchase was made.

## Proposed new catalogue entries

All keys below are new. Prices are compared with current furniture prices and
remain **provisional pending checkpoint review and the later #14 economy work**.
Crop rectangles and source files are in the [review manifest](issue-2/manifest.json).

| Collection | Proposed key / name | Coins | Floor space | Placement |
| --- | --- | ---: | --- | --- |
| Kitchen | `kitchen_fridge` — Cream fridge | 140 | 2x2 | Floor; blocks walking |
| Kitchen | `kitchen_stove` — Kitchen stove | 110 | 2x2 | Floor; blocks walking |
| Kitchen | `kitchen_counter` — Kitchen counter | 50 | 2x2 | Floor; blocks walking |
| Kitchen | `kitchen_sink` — Kitchen sink unit | 80 | 2x2 | Floor; blocks walking |
| Kitchen | `kitchen_cupboard` — Wall cupboard | 45 | 2x1 | Wall; does not block walking |
| Bathroom | `bathroom_bath` — Cream bathtub | 110 | 4x2 | Floor; blocks walking |
| Bathroom | `bathroom_toilet` — Bathroom toilet | 60 | 2x2 | Floor; blocks walking |
| Bathroom | `bathroom_basin` — Bathroom basin | 45 | 2x1 | Floor; blocks walking |
| Bathroom | `bathroom_cabinet` — Tall bathroom cabinet | 40 | 1x1 | Floor; blocks walking |
| Bathroom | `bathroom_mat` — Mint bath mat | 20 | 4x2 | Rug; walk over it |
| Bedroom | `bedroom_nightstand` — Cream nightstand | 35 | 1x1 | Floor; blocks walking |
| Study | `study_desk` — Small oak desk | 55 | 1x1 | Floor; blocks walking |
| Study | `study_chair` — Study chair | 20 | 1x1 | Floor; blocks walking |

Price reasoning:

- The fridge/stove sit near today's 110–130 coin beds and 120 coin wardrobe.
- Counter/storage prices sit near the 50 coin small dresser and 60 coin table.
- Bath/basin/toilet prices offer a larger main piece and cheaper supporting pieces.
- Small seating stays near the 15 coin stool; the desk stays near the 60 coin table.
- The 20 coin mat sits below today's 25 coin small rug. Wall storage is comparable
  to the 30–60 coin wall-decor range.

The bath is 65 pixels wide, slightly wider than four 16px tiles, and several
sprites are much taller than their base. These are deliberate **review flags**:
check overlap, edge clipping, depth, hit testing and footprint alignment in
Phase 2. Adjust proposed footprints if the base/placement proof shows they are
misleading. Sprite size alone does not define floor space.

## Proposed floor and wall pairings

Reuse verified existing tiles first. These four pairings supply options for all
collections without requiring a second room-builder format or new theme keys.

![Suggested tile pairings from existing game artwork](issue-2/theme-pairings.png)

| Collection | Existing wall key | Existing floor key | Reason |
| --- | --- | --- | --- |
| Kitchen | `wall_mint` | `floor_grey` | Light walls and a neutral tiled floor |
| Bedroom | `wall_yellow` | `floor_default` | Warm, light colours |
| Bathroom | `wall_mint` | `floor_teal` | Cool colours beside cream fixtures |
| Study | `wall_wood` | `floor_default` | Warm wood beside desk/shelves |

These are review swatches, not product screenshots. Saved wall/floor changes
still apply only to the living room. Independent saved themes belong to #7;
Phase 4's illustrative room fixtures must state that boundary clearly.

Bitglow's kitchen archive also includes wall/floor tiles. They are not needed
for this proposal and will not be exported just because the pack contains them.

## What this means for Phase 2

```mermaid
flowchart TD
    Originals["Free Bitglow ZIPs"] --> Crops["Export only selected pictures"]
    Crops --> New["One additional furniture sheet"]
    Existing["Original LimeZu sheet"] --> Lookup["Shared sheet lookup"]
    New --> Lookup
    Lookup --> Icon["Shop and inventory"]
    Lookup --> Placed["Placed furniture"]
    Lookup --> Ghost["Placement preview"]
```

1. Export the eleven selected Bitglow pieces into one additional sheet, using
   the reviewed crop recipe. Keep notices/credits with the project.
2. Keep the two proposed LimeZu study pieces on the original sheet.
3. Add a small shared sheet registry used by Phaser, `SpriteIcon` and placement
   ghosts. Existing catalogue entries default to the original sheet.
4. Prove one old and one new item in the actual renderer. In particular, switch
   the placement ghost between sheets so it cannot retain the wrong texture.
5. Check tall fixtures, the wide bath and the small desk at phone scale. Keep
   sharp pixels; propose any visual adaptation rather than changing style silently.

No new wall/floor sheet support or database schema is needed for this selection.
The processing extension and runtime code start in Phase 2; catalogue additions
and generated SQL start in Phase 3. The research manifest is not a second runtime
catalogue or a production export pipeline.

## Evidence and how to review

- Six original free archives inspected; raw downloads remain git-ignored.
- All three Bitglow licences match byte for byte.
- Original LimeZu interiors and room-builder PNGs match committed assets byte
  for byte, tying the downloaded free licence to the artwork already in use.
- Review generator validates 20 non-empty, in-bounds crops: 13 proposals, four
  existing references and three Kenney fallback samples.
- Visually inspected the contact sheet and all four tile swatches.
- Catalogue audit passed: all 13 proposed keys are unique and absent from the
  current catalogue; proposed prices/footprints are positive integers and all
  four tile pairings refer to actual wall/floor catalogue entries.
- Rebuilding both review pictures produced byte-identical PNGs with Pillow
  12.3.0. All six source archive/licence fingerprints were rechecked. Ruff lint
  and formatting checks pass for the review helper.
- App source, production image files, catalogue, seed SQL and runtime behaviour
  are unchanged. No application servers or Docker/browser test services were started.

To reproduce the pictures, obtain the free archives from the source pages,
save them under the local archive names in `manifest.json`, then run:

```sh
python docs/issue-2/build_review.py
```

The helper requires Pillow 10.1 or later (validated with 12.3.0), checks the
archive hashes it uses, and reads source images directly from those ZIPs. It
makes no network requests and does not
extract packs into the app. Normal application builds do not depend on it.

**M1 approved:** the user chose the full reviewed set. Prepare all 113 assets in
Phase 2, preserving the original source notices and keeping ordinary builds
independent of raw downloads. Recheck footprints/rendering as planned.
