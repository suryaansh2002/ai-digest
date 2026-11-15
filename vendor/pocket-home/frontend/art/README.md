# Reproducing the room artwork

Ordinary application builds use the committed PNG and generated frame metadata.
They do not need Python, source packs, downloads or a running database.

Issue #21's approved sit/sleep package is reproduced separately with
`npm.cmd run art:poses` and checked with `npm.cmd run art:poses -- --check`.
It reads the pinned committed Phase 2 `poses.png`, `proof.json` and evidence,
not ignored raw packs. Generated runtime files live in `src/game/` and
`public/assets/characters/poses/v1/`; `character-poses.json` records provenance.
Exporter tests verify reproducibility, changed-input refusal, all eight looks
and complete bounded entry/hold/exit sequences. To change the art, update the
source recipes, review a new proof, then explicitly update its approved hashes.
Do not regenerate historical proof checkpoints against later runtime code.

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

## Issue #21 pose drawing references

The [Phase 1 audit](../../docs/ISSUE_21_PHASE_1_AUDIT.md) and
[drawing guide](../../docs/ISSUE_21_DRAWING_GUIDE.md) cover sitting/sleeping in the
current styles. `docs/issue-21/phase-1/index.html` is a local-file review gallery,
not a game server. Its Play/Step controls inspect existing source sitting art.
Copy Luke/Ari transparent starter sheets into `art/original/character-poses/`
before drawing; regeneration replaces the review outputs. Preserve native scale,
palette, identity and separate source layers. No new runtime poses are adopted yet.

From the repo root, use the pinned Node and existing Pillow 13 environment:

```powershell
frontend/node_modules/.bin/tsx.cmd frontend/scripts/review_furniture_interactions.ts
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_sit_sleep_audit.py
```

Append `--check` to each command to compare without writing. The generator uses
the already-ignored LimeZu/Bumblebee research ZIPs; it never edits game assets.
Review the small two-character proof before expanding to every character/view.

The user then requested a full furniture-view audition. The
[rotation review](../../docs/ISSUE_21_ROTATION_REVIEW.md) adds an explicit
default-deny item/view recipe, paired layouts and four-LimeZu pose candidates.
It does not complete the two-family proof or adopt runtime art. Generate with
`art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_furniture_pose_review.py`
from the root; append `--check` to compare. The self-contained output is
`docs/issue-21/rotation-review/index.html`. The separate browser check script starts
temporary Chromium/WebKit sequentially and requires the user's process permission.

## Issue #21 two-style action proof

[Phase 2](../../docs/ISSUE_21_PHASE_2_ART_PROOF.md) adds eight-look native pose
recipes, three-frame entry/exit and shared gallery/Phaser choreography. From the
repo root, run `frontend/node_modules/.bin/tsx.cmd frontend/scripts/export_pose_style_runtime.ts`
then `art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_pose_style_proof.py`.
Append `--check` to compare without writing. The offline preview is
`docs/issue-21/phase-2/index.html`; the source/native-art contact sheet is beside it.
`frontend/scripts/check_pose_style_proof.ts` starts an owned temporary artwork
server and browsers sequentially; ask for permission first. No backend, Docker,
personal dotenv, speaker output or production feature is involved. Review new
poses before Phase 3 adoption; the fixture does not implement real seat ownership.
