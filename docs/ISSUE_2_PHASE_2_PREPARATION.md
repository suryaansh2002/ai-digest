# Issue #2, Phase 2: image preparation and rendering

Branch: `feature/2-room-art`. Phase 1 selection/approval commit: `8b91e68`, pushed.

**Phase 2 complete (M2).** All 113 selected assets are prepared. Static, unit,
build and real-browser checks pass; Chromium/WebKit screenshots were inspected.
The new assets are not shop entries until Phase 3. All temporary test services
are stopped; port 4179 is closed. No Docker or backend was started.

## What changed

```mermaid
flowchart LR
    Sources["Pinned free source files"] --> Recipe["Production crop/layer recipe"]
    Recipe --> PNG["111 sprites in one new atlas"]
    Recipe --> Legacy["2 references to the original sheet"]
    PNG --> Registry["Shared sheet lookup"]
    Legacy --> Registry
    Registry --> Icons["Shop/inventory icons"]
    Registry --> Placed["Placed furniture"]
    Registry --> Ghost["Placement preview"]
```

- `frontend/art/room-furniture.json` records source fingerprints, native crops,
  three counter/appliance compositions and source notices. It has no prices or
  purchase flags, preserving the TypeScript catalogue's existing responsibility.
- `process_art.py --rooms` exports through `room_art.py`, validates sources and
  notices, packs sorted keys with transparent padding, and stages output files.
  `--check` does not write; a missing/changed input fails before output writes.
  The original no-argument LimeZu copier still works and preflights both inputs.
- The new atlas is **512 x 480**, **34,641 bytes**, for 111 sprites. Two study
  entries keep their original source coordinates. No source art is rescaled or
  recoloured. PNG alpha is copied once, avoiding dark translucent edges.
- `itemSheets.ts` provides one lookup for image paths/dimensions and selected
  frame references. Catalogue entries can specify a sheet; omitted values retain
  the original `interiors` sheet.
- `FurnitureLayer` registers frames on the proper texture and updates texture
  together with frame when a placement ghost changes sheets. Selection, hit
  testing, flip, positioning and disposal retain the existing behaviour.
- `SpriteIcon` retains its key-based API and uses a presentation component that
  also accepts prepared definitions for the proof fixture. The app's catalogue
  entries and purchase behaviour remain unchanged in this phase.
- About includes the new creators, Antea's CC BY 4.0 link and the source/change
  record. The local notice is included in the production PWA precache.

## Verification

| Check | Result |
| --- | --- |
| Phase 1 | Approved all 113; committed/pushed as `8b91e68` |
| Frontend suite, including renderer and attribution regressions | 386 tests / 51 files passed |
| Exporter tests | Eight pass: deterministic packing, native alpha/gutters, compositions, failed input/notice handling, stale check mode, bounded paths and isolated CLI |
| Lint and formatting | Frontend passed; exporter Ruff checks pass |
| Typecheck and production/PWA build | Passed; existing large-bundle warning remains |
| Real-input no-write export check | Passed through `npm.cmd run art:rooms -- --check` |
| Approved artwork preservation | All 113 exported RGBA sprites exactly match the Phase 1 recipes; 111 atlas frames have transparent gutters; original sheets are byte-identical to HEAD |
| Independent export | Three outputs reproduced byte for byte in an owned temporary directory, then removed |
| PWA precache | Built worker includes the atlas and local notice; 51 precache entries |
| Real Phaser + React proof | Two tests pass: one each in Chromium and WebKit, sequentially; both screenshots inspected |
| Proof configuration | Limited Vite dependency scanning to the fixture entry; repeat run passes without the initial unrelated PWA dependency-scan warning |
| Process cleanup | Test runner exited successfully; port 4179 closed; no proof server/runner remains |
| Database/integration tests | Not required here: no SQL/RPC or backend application changes |
| Full two-player/offline/physical phone acceptance | Phase 4 |

The proof renders old/new icons and furniture, checks canvas pixels and actual
texture/frame state, then switches the placement preview old -> new -> old.
It is isolated from authentication, Supabase, API extras and personal dotenv.

The 65px bathtub uses a 5x2 footprint in the proof fixture. Its picture fits
inside that footprint in both inspected renders; carry this width into Phase 3
catalogue integration. The original Phase 1 4x2 value was a proposal. Room-edge
placement and the full catalogue still need Phase 3/4 checks.

### Rendering evidence

These are developer fixtures, not new shop entries or the four furnished room
examples planned for Phase 4. The tests check real texture/frame selection,
canvas pixels, icon image paths and switching the ghost old -> new -> old,
then hiding it. No page errors or failed requests were observed.

![Chromium rendering proof](issue-2/phase-2-rendering-chromium.png)

[WebKit rendering proof](issue-2/phase-2-rendering-webkit.png) shows the same
furniture and preview at its device pixel ratio. The two browsers use different
platform fonts; this fixture intentionally does not load the product stylesheet.

## Reproduction and next checkpoint

Commands, pinned inputs and source permissions are in
[`frontend/art/README.md`](../frontend/art/README.md). Ordinary app builds only
need committed outputs. CI runs the synthetic exporter tests without raw packs,
and the renderer proof is separate from the Supabase browser suite.

M2 is complete. Stop for the phase checkpoint before starting Phase 3. Phase 3
will append the 113 selected purchase entries, use the prepared frames, generate
catalogue SQL/guide tables, and verify buying/placing them. Hosted SQL and
deployment are separate authorized actions.
