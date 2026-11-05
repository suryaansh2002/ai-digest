# Issue #2: room artwork plan and progress

**Issue:** [#2 — Free artwork for indoor rooms](https://github.com/suryaansh2002/pocket-home/issues/2)

**Branch:** `feature/2-room-art`

**Started from:** updated `main`, commit `738dee7`

**Plan created:** 2026-11-03

**Status:** Phase 1 complete, committed/pushed as `8b91e68`. Phase 2 complete
(M2, `1195e49`, pushed): reproducible artwork and shared rendering verified in
Chromium/WebKit. Phase 3 (M3) is complete: all 113 additions are integrated,
generated SQL/guide tables match, and purchase/placement checks pass.
See [Phase 3 implementation and evidence](ISSUE_2_PHASE_3_CATALOGUE.md).
On 2026-11-03 the user selected all 113 additions, authorized Phases 2 and 3,
and approved their temporary verification services. Phase 3 is pushed as `9e4b7c6`;
Phase 4 local automated/visual acceptance (M4) is complete. Physical iPhone
review remains unperformed; see [acceptance evidence](ISSUE_2_PHASE_4_ACCEPTANCE.md).
Phase 5 is in progress: [PR #49](https://github.com/suryaansh2002/pocket-home/pull/49) is open against main.
Latest-main integration and remaining release gates are in [the handoff](ISSUE_2_PR_HANDOFF.md).
See [Phase 2 implementation and evidence](ISSUE_2_PHASE_2_PREPARATION.md).

Review: [Phase 1 findings and pictures](ISSUE_2_PHASE_1_ASSET_REVIEW.md).

The initial visual direction received positive user feedback. The user requested
more optional purchases; [the expanded review](issue-2/EXPANDED_REVIEW.md) adds 100
candidate options with IDs across five collections. All 100 plus the original
13 are selected. Their proposed prices are integrated unchanged; four footprint
corrections are recorded in the Phase 3 evidence. Existing catalogue rules remain stable.

## 1. What we are building

Give players enough matching furniture to decorate a kitchen, bedroom, bathroom
and study. Supply suitable floor and wall options too.

Think of issue #1 as building the rooms. This issue supplies the furniture shop
and the pictures used to draw that furniture.

```mermaid
flowchart LR
    Rooms["Rooms already exist"] --> Shop["Add matching furniture to the shop"]
    Shop --> Buy["Buy with shared coins"]
    Buy --> Place["Place in any room"]
    Place --> Home["A furnished home"]
```

Furniture stays usable in any room. A kitchen sink is a suggestion for a kitchen,
not a restriction on where the player can put it.

### What each collection should provide

This is a proposed shopping list. Phase 1 will confirm which pieces have suitable
free artwork. Existing good pieces count toward a complete collection; we do not
need duplicate beds or shelves just to increase the item count.

| Collection | Main pieces to look for | Finishing touches |
| --- | --- | --- |
| Kitchen | Fridge, stove, sink/counter | Cupboard, small kitchen decor |
| Bedroom | Bed, bedside storage, wardrobe | Lamp, rug, mirror |
| Bathroom | Toilet, basin, bath or shower | Towel storage, mirror, bath mat |
| Study | Desk, chair, bookshelf | Desk lamp, books or small decor |

Each collection also gets a suggested floor/wall pairing and a furnished example.
Aim for a useful small set, rather than lots of near-identical colour variants.

**A study is a furniture collection.** The house currently offers living,
kitchen, bedroom and bathroom templates. Players can name a bedroom “Study” and
decorate it with a desk. This issue does not add a fifth room template or alter
the house caps.

## 2. How it will look to a player

The player uses the existing shop and edit controls.

```mermaid
flowchart TD
    Open["Open Shop"] --> Pick["Choose a new item"]
    Pick --> Buy["Buy it"]
    Buy --> Inventory["Item appears in inventory"]
    Inventory --> Room["Open the room to decorate"]
    Room --> Edit["Place, move or flip the item"]
    Edit --> Save["Partner sees it; it survives reload"]
```

Example: buy a desk, open a bedroom named “Study”, and place the desk beside a
bookshelf. No new navigation screen or room-specific shop tabs are needed.

### Floor and wall boundary

Today, saved wall/floor choices apply only to the living room. Other rooms render
the default tiles. The shop already explains this limitation.

For #2, deliver usable tile options and show suggested combinations in review
layouts. Existing matching tiles can be reused. A new theme key is added only
when its renderer and shop preview both work; a label with no working tiles is
not a finished option.

Saving a separate wall/floor choice for each room belongs to **#7**. Review layouts
can demonstrate the art using test fixtures without claiming that independent
room themes are available in the product. Mark these illustrations clearly.

```mermaid
flowchart LR
    Art["#2: furniture and tile options"] --> Preview["Furnished review layouts"]
    Art --> Themes["#7: choose and save themes per room"]
```

## 3. Simple architecture

An image sheet is one large picture holding many small furniture pictures. The
catalogue tells the game which small picture to use, its price and how much
floor space it occupies.

```mermaid
flowchart TD
    Pack["Free source artwork"] --> Licence["Check licence and visual match"]
    Licence --> Script["Art processing script"]
    Script --> Images["Small, consistent game image sheets"]
    Images --> Catalogue["Catalogue: name, price, picture, footprint"]
    Catalogue --> Icon["Shop and inventory picture"]
    Catalogue --> Scene["Furniture drawn in the room"]
    Catalogue --> Sync["catalog:sync"]
    Sync --> SQL["Generated database catalogue"]
    Sync --> Guide["Generated guide price tables"]
```

There is still one catalogue: `frontend/src/game/catalog.ts`. The issue body
mentions `src/data`, but the current source of truth is `src/game/catalog.ts`.
The database validates purchases from the generated catalogue; it does not need
to store image coordinates or image URLs.

### Small extension for multiple image sheets

Currently, both the shop and game assume every furniture image is in the same
LimeZu sheet. New packs may need their own sheets.

Proposed change:

- Add a small typed sheet registry: sheet ID, public image path and dimensions.
- Give a catalogue item an optional sheet ID. Existing entries keep the original
  sheet as their default.
- Make the shop icon, placed furniture and placement ghost resolve the same
  sheet. Changing a ghost between sheets must change its texture as well as frame.
- Load each required sheet once and retain the existing room object cleanup.
- If new wall/floor sheets are necessary, extend the theme mapping with the same
  sheet information. Keep existing theme keys and their fallback behaviour.

```mermaid
flowchart LR
    Old["Existing sofa"] --> Default["Original sheet"]
    New["New fridge"] --> Added["Additional sheet"]
    Default --> Resolver["Shared image lookup"]
    Added --> Resolver
    Resolver --> Shop["Shop icon"]
    Resolver --> Furniture["Placed furniture"]
    Resolver --> Ghost["Placement preview"]
```

Use this extension only where the chosen assets require it. Keep the original
asset coordinates, catalogue keys, prices and starter grants stable.

### A picture and a footprint are different

A tall cupboard may have a tall picture while occupying only a small patch of
floor. Choose footprints by the object's base, then check the result visually.

```text
What you see                 Space used for placement

  +----------+
  | cupboard |
  |          |                 +----+----+
  |          |                 |tile|tile|
  +----------+                 +----+----+
      picture                   two floor tiles
```

Keep the existing 16-pixel tile scale and three-quarter top-down view. Preserve
sharp pixels, transparent backgrounds and believable size beside an avatar.
Furniture retains the existing walking, overlap, layering and flip rules.

## 4. Asset and price decisions

Phase 1 records each candidate in a table: source URL, author, actual licence
text/file, allowed use, visual match, available pieces and decision. Do not treat
“free download” as permission to use or redistribute a pack.

Prefer CC0 or suitable CC-BY sources. Recheck the exact downloaded licence for
existing LimeZu free assets; this repo currently records them as non-commercial.
Use no paid assets or commissions. If no suitable free piece exists, record the
gap and discuss a smaller set or original artwork before proceeding.

Keep downloads in ignored `art/raw/`. Commit only permitted processed assets,
required notices/credits and the processing recipe. Record source versions or
hashes and crop coordinates so another developer can reproduce the results.
The raw directory was absent at the initial audit; the pinned research downloads
are now available locally in `art/raw/issue-2-research/`. Ordinary app builds must
use committed outputs and require
neither raw packs nor downloads.

New item prices should follow comparable existing furniture. Phase 1 proposes
the actual numbers for review and records why. Coordinate with #14's economy
work through the plan/PR; this issue does not rebalance existing items or change
room expansion prices. New furniture is bought normally, not granted at login.

## 5. Phases and milestones

Keep all phases on this branch and in one PR. Update this file after every phase
with changed files, check results and unresolved decisions. Stop at each phase
checkpoint for review before starting the next phase. Ask before starting local
servers, Docker stacks or browser test services.

```mermaid
flowchart LR
    P1["1. Pick the art"] --> P2["2. Prepare the images"]
    P2 --> P3["3. Add shop items"]
    P3 --> P4["4. Test and furnish examples"]
    P4 --> P5["5. Review and release handoff"]
```

| Phase | Work | Checkpoint / milestone | Status |
| --- | --- | --- | --- |
| 1 — Choose | Audit existing art; verify candidate licences; compare style; propose item list, tile pairings, footprints and prices | **M1:** A reviewed asset list, contact sheet and recorded gaps; each adopted asset has permission evidence | Complete; all 113 selected by user |
| 2 — Prepare | Extend `process_art.py` as needed; export deterministic sheets; add the shared sheet lookup if required; verify one old and one new sprite through icon/game/ghost | **M2:** Reproducible image outputs and working rendering without publishing the full new catalogue | Complete; M2 browser proof and screenshots verified |
| 3 — Integrate | Append approved catalogue entries; wire supported tile options; run `catalog:sync`; update asset credits, guide and spec | **M3:** New furniture can be bought and placed using the existing flow; generated SQL and docs match | Complete; M3 purchase/placement and generated outputs verified |
| 4 — Verify | Add targeted regressions; check the real purchase/placement flow; furnish four example layouts; collect screenshots and build/PWA evidence | **M4:** Relevant checks pass, layouts look consistent and known limitations are documented | Local automated/visual complete; physical iPhone review pending |
| 5 — Review | Prepare one PR with `Closes #2`, asset provenance, screenshots and catalogue deployment instructions; resolve review feedback | **M5:** Other developer approves, required CI is green and release checks/results are recorded | PR #49 open; CI, review and release outcomes pending |

### Phase 1: decide before building

- [x] Inventory useful existing furniture and wall/floor tiles.
- [x] Find candidates for missing kitchen, bathroom and study pieces.
- [x] Read exact licences and record adoption/rejection reasons.
- [x] Make a contact sheet: candidates beside current furniture and an avatar.
- [x] Propose the final new items, footprints, prices and four tile pairings.
- [x] Record what will reuse existing assets and what requires another sheet.
- [x] Review visual fit and unresolved gaps before Phase 2. User selected all 113;
  verify actual room fit during Phase 2 without dropping selected artwork silently.

**Deliverable:** A clear answer to “which artwork are we using, and why?” No
production catalogue changes yet.

### Phase 2: prepare images and prove they render

- [x] Keep processing configuration explicit and repeatable; give missing inputs
  a useful error rather than silently producing incomplete output.
- [x] Preserve original sheets and export only the new sheets that are needed.
- [x] Add shared sheet lookup to the loader, furniture layer and `SpriteIcon`
  where needed. Include ghost texture changes between sheets.
- [x] Confirm native sizes, transparency and crop bounds against all approved recipes.
- [x] Confirm crisp pixel rendering visually in the real browser proof.
- [x] Compare output from repeated processing with the same inputs.
- [x] Verify existing items still render correctly in Chromium/WebKit and unit regressions.

**Deliverable:** Game-ready images and a small rendering proof, using fixtures
where necessary before the full catalogue is added.

### Phase 3: connect to the existing shop

- [x] Append approved items to `catalog.ts`; retain existing IDs and starters.
- [x] Set correct placement layer, footprint, walking rules and price per item.
- [x] Reuse the four verified wall/floor pairings; no new theme keys or sheets are needed.
- [x] Generate `backend/supabase/seed_catalog.sql` and guide tables through
  `npm run catalog:sync`; inspect the diff for unrelated price/grant changes.
- [x] Update `docs/ASSETS.md`, `docs/GUIDE.md` and `PROJECT_SPEC.md`.
- [x] Check purchase and placement against a disposable database after process
  approval. Generating SQL does not apply it to the hosted database.

**Deliverable:** A player can buy the new furniture and decorate an existing room.
No database schema migration is expected. If one becomes necessary, explain the
reason first and choose its number after the latest migration on main.

### Phase 4: test behaviour and appearance

| Check | What it protects | Evidence to record |
| --- | --- | --- |
| Asset/catalogue validation | Unique keys, real files, valid sheet/crop bounds, positive footprints, valid prices | Targeted automated checks |
| Shared image lookup | Same artwork in shop, inventory, room and ghost; old-sheet defaults still work | Unit/component tests plus actual rendered browser checks |
| Placement rules | Bounds, collisions, wall/floor layers, rugs and paths remain correct for new shapes | Existing placement suite plus new cases where behaviour differs |
| Catalogue generation | SQL and guide agree with the source catalogue; existing starters/prices retained | Generated diff and repeat sync with no further changes |
| Real purchase and persistence | Correct coin debit; item usable in another room; partner sees it; reload retains it | Extend an existing browser journey with representative new items |
| Offline/PWA | New images are included in the built cache; saved furniture draws offline and writes stay disabled | Production build plus offline browser check |
| Visual review | No clipped pictures, mixed scale, seams or misleading footprints | Kitchen, bedroom, bathroom and study screenshots; phone review |

Run frontend lint, typecheck, tests and production build. Run database tests
because generated catalogue SQL changes; add focused SQL assertions if new
catalogue data introduces a case not covered already. Backend checks are needed
if backend Python changes. Use Chromium/WebKit for changed browser journeys;
record physical iPhone review separately from WebKit automation.

Avoid a new test for every identical decorative variant. Test the important
differences: multiple sheets, a tall object, a blocking object, wall decor and a
non-blocking rug. Record failures and fix regressions before marking M4 complete.

**Deliverable:** Four understandable furnished examples plus evidence that new
items work through the real app, including the offline saved copy.

### Phase 5: make the change reviewable

- [x] Recheck latest main for catalogue conflicts and keep changes append-only. Main `841f014` is integrated; ten new prices were aligned to its existing economy bands.
- [x] Open/update the single issue PR with `Closes #2` and all four screenshots: [#49](https://github.com/suryaansh2002/pocket-home/pull/49).
- [x] Link licence evidence and describe how to reproduce processed artwork.
- [x] State any missing pieces or deferred per-room theme controls plainly.
- [x] Prepare catalogue seed deployment steps in [the handoff](ISSUE_2_PR_HANDOFF.md).
  Operator review and hosted authorization remain pending; generation does not apply SQL.
- [ ] Check old-client/update behaviour for new catalogue keys before hosted
  purchases are exposed; new furniture must not appear invisible on stale clients.
- [ ] Record reviewer approval, required CI, merge and post-release smoke results
  when they actually occur.

**Deliverable:** One reviewed art/catalogue PR and an explicit release handoff.

## 6. Expected files

| File / location | Intended responsibility |
| --- | --- |
| `frontend/scripts/process_art.py` | Reproducible image processing; preserve existing outputs |
| `frontend/public/assets/` | Permitted processed images and required notices |
| Small processing manifest / recipe, location chosen in Phase 1 | Source versions/hashes, crops and output mapping |
| `frontend/src/game/catalog.ts` | Append approved items and prices |
| Small typed sheet registry, if required | One lookup shared by UI and game |
| `frontend/src/game/scenes/RoomScene.ts` | Load required sheets and supported tile options |
| `frontend/src/game/entities/FurnitureLayer.ts` | Resolve frames for items and placement ghosts |
| `frontend/src/ui/SpriteIcon.tsx` | Use the same sheet and crop for shop/inventory |
| `frontend/src/game/themes.ts`, if required | Working mappings for new tile options |
| `backend/supabase/seed_catalog.sql` | Generated purchase catalogue; never hand-edit |
| `frontend/tests/`, `frontend/e2e/`, SQL tests where needed | Focused validation and regressions |
| `docs/ASSETS.md`, `docs/GUIDE.md`, `PROJECT_SPEC.md` | Accurate asset credits, prices and player behaviour |
| This file | Phase status, decisions, results and review links |

No new framework or service is proposed. Core gameplay continues to work without
FastAPI. Rotation (#3/#10), furniture interactions (#21/#22), gardens (#9), pet
roaming (#15), property purchases (#27) and richer navigation/themes (#7) retain
their own issue scope.

## 7. Final acceptance and results

- [x] Kitchen, bedroom, bathroom and study each have a useful matching collection.
- [x] Each collection has suitable floor/wall options and a furnished screenshot.
- [x] All adopted artwork has verified source, author, licence and required credit.
- [x] New furniture works in shop, inventory, placement preview and the room.
- [x] Purchases, partner sync, reload and offline drawing are verified.
- [x] Existing catalogue entries, starter grants and room expansion rules survive.
- [x] Generated catalogue SQL and guide tables match the TypeScript catalogue.
- [x] Relevant automated checks pass; actual results and remaining limitations are recorded.
- [ ] One PR is reviewed by the other developer and required CI passes.
- [ ] Hosted catalogue deployment and post-release smoke results are recorded
  separately when authorized and performed.

| Result | Current evidence |
| --- | --- |
| Branch | Created from updated main; working branch is `feature/2-room-art` |
| Implementation | Phases 1-4 pushed; main `841f014` integrated in `a759305`; PR #49 open. Phase 5 review/CI/release outcomes pending. |
| Adopted assets / approved prices | All 113 selections integrated; ten new mat/wall prices aligned to main's 25-coin minimum. Four footprint corrections documented; all 50 original entries/prices unchanged. |
| Automated checks | After main integration: 574 frontend tests / 67 files, lint/format, catalogue check, typecheck and production/PWA build pass. Phase 4 browser/SQL evidence applies to `87cd6ee`; current integrated CI is pending. |
| Local services | Approved scratch Postgres, Supabase/API/app services and sequential browsers completed and stopped; temporary accounts/data cleaned. Zero containers before stopping the test-started Docker Desktop engine; no owned app/browser processes or fixture listener remain. |
| Screenshots / manual review | Four furnished illustrations, all 113 shop icons, 390px example and two real production offline screenshots inspected. Theme pairings are illustrative (#7); physical iPhone checks remain unperformed. |
| PR / hosted changes | [PR #49](https://github.com/suryaansh2002/pocket-home/pull/49) open against main; no hosted SQL/deployment or merge performed. |

## 8. Change log

| Date | Phase | Change | Next checkpoint |
| --- | --- | --- | --- |
| 2026-11-03 | Planning | Read issue #2, current catalogue, image loader, placement layer, icon renderer, art script and contribution/testing rules. Wrote this plan. | Discuss the plan, then authorize Phase 1 |
| 2026-11-03 | Approval | User approved the design, plan commit/push and Phase 1 research. | Complete the Phase 1 asset shortlist before beginning Phase 2 |
| 2026-11-03 | Plan commit | Committed and pushed the approved plan as `c416916` on the single issue branch. | Phase 1 research |
| 2026-11-03 | Phase 1 research | Added [asset review](ISSUE_2_PHASE_1_ASSET_REVIEW.md), [source/crop manifest](issue-2/manifest.json), six archive fingerprints, four licence records, a 20-sprite contact sheet and four tile swatches. Recommended eleven Bitglow pieces plus two existing LimeZu study crops; Kenney remains a fallback. Source licences verified from archives; existing LimeZu PNGs byte-match the free source. | Review the source choice, visual fit, provisional prices and footprints; do not start Phase 2 yet |
| 2026-11-03 | Phase 1 verification | Review generator passed 20 crop checks; Node catalogue audit passed 13 unique new keys, positive integer prices/footprints and four real theme pairs; all six archive/licence hashes match; picture rebuild is byte-identical with Pillow 12.3.0; Ruff lint/format passed. No runtime code, catalogue SQL or production assets changed, so app/database/browser suites were not run for this research checkpoint. | M1 review pending; Phase 2 not started |
| 2026-11-03 | Expanded Phase 1 review | User liked the baseline artwork and requested more coin-purchasable variety. Prepared five additional boards with 60 candidates from the same checked free Bitglow archives, plus selection IDs, crop recipes and price proposals. Other creator sources were screened and recorded in the review index. No production catalogue or starter grants changed. | Open the boards in VS Code and let the user select additions before Phase 2 |
| 2026-11-03 | Expanded review verification | Sixty extra crops passed bounds/non-empty checks; 73 combined proposed keys and sprite crops are distinct. Labels fit, wall footprints fit the wall band, five boards rebuild byte for byte, original shortlist images are unchanged, source fingerprints and Ruff checks pass. Opened five boards and the index in VS Code. | Await user selection of additional items; Phase 2 not started |
| 2026-11-03 | More variety across all collections | Added eight options per collection (40 more, 100 expanded plus 13 baseline). New designs include appliance counters, computer desks, printer furniture, clawfoot bath, shower, vanity, lighting and decor. Inspected Biruk/Antea ZIPs and FrozenTaurus PNG, verified creator-page permissions (Antea explicitly links CC BY 4.0), recorded fingerprints and credits, and added review-only appliance/counter layer recipes. No production assets or app behaviour changed. | Review the newest IDs 13-20, then settle the Phase 2 selection |
| 2026-11-03 | Full variety review verification | All 113 rendered proposals have distinct images and unique new keys. One hundred expanded IDs, crops, three baked layer recipes, label bounds, prices, footprints and wall-band fit pass. Eight archive fingerprints plus one original PNG fingerprint match; five expanded boards rebuild byte for byte; baseline PNGs remain unchanged; Ruff lint/format passes. No app/database/browser services started. | Refreshed boards available in VS Code; confirm the Phase 2 selection |
| 2026-11-03 | M1 approval | User explicitly selected all 113 assets, requested Phase 1 commit/push and authorized Phase 2. Source choices are settled; preserve all selected assets. | Commit/push Phase 1, then prepare deterministic production artwork and shared rendering support |
| 2026-11-03 | Phase 1 commit/push | Committed all selected artwork research and M1 approval as `8b91e68`, pushed to `origin/feature/2-room-art`. | Phase 2 authorized by the same user request |
| 2026-11-03 | Phase 2 preparation | Added pinned production crop recipe/exporter, a 512x480 atlas (111 sprites) plus two old-sheet references, shared sheet registry, loader/icon/furniture/ghost support, source credits/PWA notice, and targeted tests/CI. Existing shop entries, prices and grants are unchanged. | Finish real Phaser/React browser proof before M2; do not start Phase 3 |
| 2026-11-03 | Phase 2 verification | 386 frontend tests / 51 files and eight exporter tests pass; lint/format, typecheck, build and Ruff pass. All 113 exported RGBA sprites exactly match approved recipes, transparent gutters checked, original sheets unchanged, scratch export byte-identical. Built PWA precaches atlas and notice (51 entries). Standalone Chromium/WebKit proof is ready; process approval is pending. Atlas visually inspected; no services started. Details: [Phase 2 evidence](ISSUE_2_PHASE_2_PREPARATION.md). | M2 remains in progress until actual browser proof and screenshot inspection |
| 2026-11-03 | M2 verification | User approved the temporary rendering tests. Chromium and WebKit each pass the actual Phaser/React proof, screenshots inspected and saved under `docs/issue-2/phase-2-rendering-*.png`. Restricted Vite scanning to the fixture entry after an unrelated PWA scan warning; repeat run clean apart from terminal colour notices. Typecheck, lint and format rechecked. Temporary services stopped; port 4179 closed. | M2 complete; stop for review before Phase 3 shop integration |
| 2026-11-03 | Phase 2 push / Phase 3 approval | Pushed `1195e49` on the same branch. User authorized Phase 3 and temporary scratch DB, Supabase/API/app and sequential browser testing. | Integrate the selected catalogue entries and verify M3 |
| 2026-11-03 | M3 integration and verification | Added all 113 selected paid entries (163 total), retained all 50 original definitions/seed rows, corrected four footprints, regenerated SQL/guide and added no-write `catalog:check` in CI. 390 frontend tests / 52 files, seven SQL suites, four full-app plus two renderer browser checks, lint/format and production/PWA build pass. Inspected kitchen screenshots; temporary data/services cleaned and test-started Docker Desktop stopped. Details: [Phase 3 evidence](ISSUE_2_PHASE_3_CATALOGUE.md). | M3 complete; stop for review before Phase 4 furnished examples and wider acceptance |
| 2026-11-03 | Phase 3 push / Phase 4 approval | Pushed `9e4b7c6` on the same issue branch. User approved Phase 4 and sequential temporary verification services. | Build the four examples and complete relevant visual/offline acceptance |
| 2026-11-03 | M4 local acceptance | Added four validated furnished examples, all-113 icon/frame checks, a tall-picture/layer regression, and a production purchase/flip/offline/reconnect journey. Corrected fixture path layouts, icon utility styling, Node JSON import compatibility and production test setup (no debug hooks). 395 unit/component tests, eight exporter tests, seven SQL suites, 20 distinct app checks across regression/targeted runs and four renderer checks pass; lint/format, typecheck, build and drift checks pass. Inspected four layouts, shop icons, phone-width and offline screenshots. All temporary resources cleaned. [Full evidence](ISSUE_2_PHASE_4_ACCEPTANCE.md) records initial harness failures and remaining physical-device checks. | Local M4 complete; stop before Phase 5 PR/release handoff. Physical iPhone review is not recorded as passed |
| 2026-11-03 | Phase 5 PR preparation | User requested push and PR. Integrated latest main `841f014` (one npm-script conflict resolved by preserving both command sets), raised ten new mat/wall prices to its existing 25-coin minimum, regenerated SQL/guide, refreshed economy model outputs and added [release handoff](ISSUE_2_PR_HANDOFF.md). 574 frontend tests / 67 files and lint/format, catalogue check, typecheck/build pass. Pushed merge commit `a759305`; opened [PR #49](https://github.com/suryaansh2002/pocket-home/pull/49) with `Closes #2`, source evidence and four screenshots. No local services started for PR preparation. | Await current-head CI and other developer review; mixed-version new-item and physical iPhone acceptance plus hosted release remain separate gates |

When updating a phase, add the commit or changed files, exact checks and outcomes,
any failed checks, remaining decisions, and the next checkpoint. A planned check
is not a passed check.
