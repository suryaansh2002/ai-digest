# Issue #2, Phase 3: connect the artwork to the shop

Branch: `feature/2-room-art`. Phase 2 commit `1195e49` is pushed.
The user authorized Phase 3 and its temporary disposable verification services.

**Phase 3 complete (M3):** 113 selected additions now join the 50 existing entries in
`frontend/src/game/catalog.ts`. Generated SQL and guide tables have 163 entries.
Static checks and real purchase/placement verification pass. Temporary services
are stopped, including the Docker Desktop engine started for these tests.
No hosted database changes or interactive preview have been made.

## How it works

```mermaid
flowchart LR
    Art["Prepared picture lookup"] --> Catalog["One catalogue: name, price, footprint"]
    Catalog --> Shop["Existing Furniture and Decor tabs"]
    Catalog --> SQL["Generated SQL: server purchase prices"]
    Catalog --> Guide["Generated guide tables"]
    Shop --> Buy["Buy with shared coins"]
    Buy --> Inventory["Shared inventory"]
    Inventory --> Place["Place in the chosen room"]
```

All selected prices carry over from Phase 1. New items are optional purchases;
the four original starter pieces, their coordinates and the 200-coin wallet
remain unchanged. The original 50 entries are retained. The two additional
LimeZu study pieces keep their original image sheet; 111 additions use the atlas.
`roomItem` only combines explicit catalogue rules with the prepared frame lookup.
Runtime code does not import the research manifests or raw source packs.

No schema migration is needed. `seed_catalog.sql` upserts catalogue rows through
the existing schema and RPCs. Generating SQL does not apply it to hosted Supabase.
The catalogue still has the existing Furniture/Decor tabs rather than new
room-specific screens. Furniture can be used in any room.

## Footprint corrections

The Phase 1 footprint values were proposals. Four adjustments keep native
pictures within the room and wall band at valid placement coordinates:

| Item | Proposed | Integrated | Reason |
| --- | --- | --- | --- |
| Cream bathtub | 4x2 | 5x2 | 65px picture exceeds four 16px tiles; Phase 2 proof uses five |
| Midnight woven rug | 4x3 | 5x3 | 68px picture exceeds four tiles |
| Olive wall cupboard | 2x1 | 2x2 | 23px picture needs two wall rows |
| Cream wall cupboard | 2x1 | 2x2 | 23px picture needs two wall rows |

All other proposed footprints are retained. Appliances and other floor items
block walking; rugs and wall decor do not. Focused placement checks cover the
larger bounds, wall band, rug overlap and avatar blocking.

## Generated output and drift checks

Run these from `frontend/` (`npm.cmd` in PowerShell):

```sh
npm run catalog:sync
npm run catalog:check
```

`catalog:sync` writes the SQL and guide tables. `catalog:check` compares both
without writing and fails if either is stale; CI runs it. The generator rejects
missing guide markers before writing either output. Original keys, prices and
starter grants must remain unchanged in the generated diff.

## Verification checkpoint

| Check | Result |
| --- | --- |
| Targeted catalogue, placement, sheet, shop and guide tests | 30 tests / five files pass |
| All 113 selected entries, prices and prepared frames | Targeted tests pass; none become starters |
| Generated SQL/guide drift check | Passes for 163 entries |
| All 50 original entries and seed rows unchanged | Exact comparison against Phase 2 definitions/seed passed |
| Full frontend suite | 390 tests / 52 files passed; final targeted catalogue/guide rerun: seven tests passed |
| Lint, formatting, typecheck, production/PWA build | Passed; 51 PWA precache entries, atlas/notice included; existing bundle-size warning remains |
| Repeat catalogue generation and no-write check | SQL/guide byte-identical on repeat; `catalog:check` leaves their modification times unchanged |
| Scratch SQL suites, including new purchase/area regression | All seven suites pass after eleven migrations and the generated seed |
| Chromium/WebKit full-app purchase, kitchen placement and partner/reload proof | Four tests pass: new journey plus existing decoration journey in each browser |
| Renderer proof using production catalogue entries | Two tests pass: one in each browser, including old/new/old preview switching |
| Cleanup of owned containers, servers and browsers | Disposable project stopped; accounts/rows/uploads cleaned; no containers remained before stopping Docker Desktop; no owned app/browser processes remain |

The SQL regression checks the 140-coin fridge purchase, insufficient funds
without a debit/item, a 55-coin original-sheet desk, kitchen persistence and
outsider denial. The browser journey buys the new-sheet fridge at its exact
price, places it in the kitchen and verifies partner sync and reload.

The initial format check reported the new browser spec; formatting was applied
and the check passed afterward. No application test failures were observed.

### Full-app evidence

These screenshots show the bought fridge after reload in the actual kitchen,
with the shared wallet at zero. They are focused purchase/placement evidence;
the four fully furnished examples remain Phase 4.

![Chromium: purchased fridge in the kitchen](issue-2/phase-3-kitchen-chromium.png)

[WebKit kitchen screenshot](issue-2/phase-3-kitchen-webkit.png), inspected at the
iPhone 13 emulation scale. WebKit automation is separate from physical iPhone
testing.

## What remains after this phase

Phase 4 covers the wider visual acceptance: furnished kitchen, bedroom, bathroom
and study examples; different sprite/layer shapes; production offline/PWA
behaviour; and the physical-device checklist. Existing theme pairings are reused.
Saved wall/floor choices still apply only to the living room; separate per-room
themes remain issue #7. A study is a renamed/decorated bedroom, not a fifth room
template. Release compatibility and hosted catalogue application remain Phase 5.

Stop at M3 for review before beginning Phase 4.
