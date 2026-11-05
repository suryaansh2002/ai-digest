# Reproducing the room artwork

Ordinary application builds use the committed PNG and generated frame metadata.
They do not need Python, source packs, downloads or a running database.

The user selected all 113 pieces in issue #2 Phase 1. `room-furniture.json` is the
production crop recipe: source fingerprints, native crop/layer coordinates and
notices. It contains no coin prices or purchase rules. `src/game/catalog.ts`
remains the source of truth for those; Phase 3 integrates all 113 shop entries.

## Inputs

Download only the free versions from these creator pages. Keep them in ignored
`art/raw/issue-2-research/`, using the local names below. The recipe pins exact
SHA-256 fingerprints and rejects different downloads. Do not commit raw packs.

| Creator source | Local file |
| --- | --- |
| [Bitglow kitchen/living](https://bitglow.itch.io/pixelinterior-livingroomkitchen), free LRK v1.1 | `bitglow-kitchen.zip` |
| [Bitglow bathroom](https://bitglow.itch.io/pixelinterior-bathroom), free BA v1.0 | `bitglow-bathroom.zip` |
| [Bitglow bedroom](https://bitglow.itch.io/pixelinterior-bedroom), free BR v1.1 | `bitglow-bedroom.zip` |
| [Biruk Okami free bathroom demo](https://biruk-okami.itch.io/pixel-bathroom-pack-free-demo) | `biruk-bathroom-demo.zip` |
| [Antea free office furniture](https://stcrbcn.itch.io/furniture-office-set) | `antea-office.zip` |
| [FrozenTaurus furniture PNG](https://luizatorello.itch.io/frozentauruss-furniture-pack) | `frozentaurus.png` |

The two selected LimeZu study sprites refer to the committed original
`public/assets/limezu/interiors.png`; its fingerprint is pinned too. It is not
rewritten. Room/floor tiles and original character sheets remain unchanged.

Permission evidence is under `docs/issue-2/licenses/`. Antea is CC BY 4.0; keep
the author, source/licence links and change notice. Other creators' custom terms
apply to their own contributions. K13/K14 combine FrozenTaurus appliances with
a Bitglow counter; K15 combines an Antea coffee machine with a Bitglow counter.
The three compositions are single furniture sprites with no tabletop system.

## Tool environment

Use Python 3.11 or later. The production exporter pins **Pillow 13.0.0**; use a
separate environment so this does not change the app or integration environment.
Pillow's [13.0.0 release notes](https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html)
document the current tool version used here. Phase 1 review pictures retain
their historical Pillow 12.3.0 evidence.

From the repository root, on Windows PowerShell:

```powershell
python -m venv art/raw/.venv-art
& ./art/raw/.venv-art/Scripts/python.exe -m pip install -r frontend/scripts/requirements-art.txt
$env:POCKET_ART_PYTHON = (Resolve-Path ./art/raw/.venv-art/Scripts/python.exe).Path
cd frontend
npm.cmd run test:art
npm.cmd run art:rooms
npm.cmd run art:rooms -- --check
```

Use `npm.cmd` in PowerShell so the npm PowerShell shim does not consume option
separators. On macOS/Linux, set `POCKET_ART_PYTHON` to the absolute path of the
environment's `bin/python` and use `npm` for the same commands. The wrapper falls
back to `python`, then `python3` if no explicit art interpreter is configured.
An explicit interpreter is never silently substituted.

## Outputs and checks

- `public/assets/rooms/furniture.png`: native pixels with transparent gutters.
- `src/game/roomArt.generated.json`: sheet dimensions/hash, 113 frame references
  (111 new atlas frames and two original-sheet references), and source credits.
- `public/assets/rooms/NOTICE.txt`: source permission and change records. This is
  linked in About and included in the PWA precache.

`--check` compares without writing. `--output-dir PATH` puts all three outputs
in a scratch directory for comparison. The exporter validates all inputs,
crops/compositions and notices before staging replacements; it does not download
files, extract packs, change the SQL catalogue or touch hosted services.

The synthetic exporter tests need no raw packs and run in CI. Frontend tests
verify the committed PNG/header/hash, frame bounds, default old-sheet handling,
icons and cross-sheet placement previews. Exporting all real inputs locally
must reproduce the committed files with the pinned toolchain.

## Rendering proof

Issue #3 adds `furniture-facings.json` for the six approved nonzero sofa views.
Using the same pinned art environment, run `npm run art:facings` or
`npm run art:facings -- --check`. Outputs are `assets/rooms/facings.png`,
`assets/rooms/FACINGS_NOTICE.txt` and `src/game/furnitureFacings.generated.json`.
This separate atlas preserves the existing 113 base frame coordinates/pixels.
It adds no new shop entry or price. Source/notice hashes and native crops are
pinned in the recipe; no bitmap rotation is used.

`npm.cmd run test:art:browser` runs a standalone proof in Chromium and WebKit
sequentially, with one temporary loopback Vite server and one browser at a time.
It uses the real icon and furniture renderers, including a switch from old to
new to old placement preview. No Supabase, Docker, backend or dotenv files are
used. The server is owned/closed by Playwright; an occupied port causes failure
instead of attaching to another process. Screenshots go to
`frontend/test-results/art-browser/`.

Phase 4 adds `art-e2e/layouts.html`: four furnished illustrations with the real
avatar, tile frame functions, furniture layer and catalogue; all 113 shop icons;
and a 390px viewport check. `art-e2e/layouts.ts` records the example placements.
Unit tests require connected paths, avatar space and no clipped pictures. Theme
pairings are illustrative, since per-room saved themes remain #7. The gallery's
fixture stylesheet includes the layout utilities used by `CatalogIcon`.

The fixture config sets [Vite's `optimizeDeps.entries`](https://vite.dev/config/dep-optimization-options.html#optimizedeps-entries)
to its own HTML entry so dependency scanning does not traverse the product's
PWA entry while the PWA plugin is intentionally absent.

Ask before starting these local services. The proof is not part of the product
navigation and is not a replacement for Phase 4's two-player purchase/offline
journeys or physical-phone review.

Issue #3 Phase 4 also adds `rotations.html` (native view/flip matrix and live
selection/preview) and `movement.html` (actual RoomScene with disposable in-memory
data and no backend). The latter disables real-time audio and checks footstep
requests rather than audible output. Its explicit dummy Supabase SDK client
configuration never points to a real project; request guards reject backend or
external traffic. See [Phase 4 evidence](../../docs/ISSUE_3_PHASE_4_SCENE.md).
