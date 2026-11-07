# Issue #5 Phase 1: current characters and compatibility baseline

Date: 2026-11-05. Branch: `feature/5-wardrobe-sprite-research`.

Status: M1 artifacts and source inspection complete; user visual acceptance is
pending. The user authorized committing/pushing this checkpoint and scouting
free character sets next. No production character changes have been made.

## Open these first

- [Character reference](issue-5/baseline-characters.png): the four existing
  characters in every direction at native 1x and the Settings picker's default 3x.
- [Every shipped frame](issue-5/baseline-frames.png): 192 frames at 2x for inspection.
- [Animated reference](issue-5/baseline-motion.gif): idle and run in all directions.
- [Inventory](issue-5/baseline-inventory.json): source/output hashes, dimensions,
  byte sizes, transparency bounds and all shipped frame bounds.

These are offline compositions of existing sprites, not screenshots from a
running app or physical iPhone. The GIF approximates the existing 6/12 fps with
GIF timing; it is not a measurement of Phaser performance. Room zoom varies by
canvas size, so the 3x examples represent picker scale rather than every room.
VS Code review was interrupted by the user's Escape key before the files opened;
do not count the references as user-approved.

## What exists

| Stable ID | Display name | Generated files | Source base |
| --- | --- | --- | --- |
| `char_01` | Luke | `GuyBlonde_{idle_anim,run}.png` | Alex |
| `char_02` | Max | `GuyBrunette_{idle_anim,run}.png` | Bob |
| `char_03` | Chloe | `GirlBlonde_{idle_anim,run}.png` | Amelia |
| `char_04` | Ella | `GirlBrunette_{idle_anim,run}.png` | Amelia |

The eight shipped PNGs total **35,565 compressed bytes**. Every sheet is
384 x 32 RGBA: 24 frames of 16 x 32, six per direction ordered right/up/left/down.
All 192 frames contain visible pixels. Their per-frame nontransparent bounds
reach x=0..16 and y=9..32 (right/bottom bounds exclusive). Some artwork reaches
the frame edge, so new hair, clothing or body widths cannot assume spare space.

The current generator swaps exact RGB colours across each complete image.
It recolours hair and changes Amelia's pink top to blue for Ella. There are no
region masks, separate face/body/clothing layers, or independent saved choices.
Shared palette entries therefore need inspection before adding region-specific
controls; a colour's presence alone does not establish which body part owns it.

## Source inventory and rights

The existing local archive is
`art/raw/issue-2-research/limezu-free-v2.2.zip`, SHA-256
`1e38aae8896ec14764a5484a6d6a90a5026c233560ee97865dc8751053fba7f0`.
Its embedded licence normalises to the existing
[permission record](issue-2/licenses/limezu-free.txt): non-commercial use and
edits permitted; commercial use and edited-asset resale forbidden. This is
local embedded evidence, not a fresh verification of the creator's current page.
The raw archive remains ignored. Review composites use only already-shipped art
inside this private project; no standalone source-pack distribution is added.

The archive contains **33 character PNGs**: eight files per Adam/Alex/Amelia/Bob,
plus a combined RPG Maker MV sheet. Adam is available in the archive but is not
offered in the current picker. The other four choices use three source bases.

| Suffix for each source base | Dimensions | Phase 1 finding |
| --- | --- | --- |
| `_16x16.png` | 384 x 224 | Combined source sheet; no action mapping assumed |
| `_idle_16x16.png` | 64 x 32 | Four static frame cells; not the animated idle input |
| `_idle_anim_16x16.png` | 384 x 32 | Current animated idle input |
| `_run_16x16.png` | 384 x 32 | Current moving input |
| `_phone_16x16.png` | 144 x 32 | Available source artwork; not loaded by the game |
| `_sit_16x16.png` | 384 x 32 | Available source artwork; not loaded by the game |
| `_sit2_16x16.png` | 384 x 32 | Available source artwork; not loaded by the game |
| `_sit3_16x16.png` | 192 x 32 | Available source artwork; not loaded by the game |

`RPGMAKERMV/Characters_MV.png` is 576 x 768. File names/dimensions establish
availability, not direction coverage, pose quality or furniture compatibility.
The older #21 statement that there is no sitting art is too broad: sitting-named
source sheets exist. Later #21/#61 work must inspect actual frames before relying
on them. No dedicated sleep/pat/throw-named file was found in this archive;
the combined sheet's action mapping has not been established.

The current production generator expects another ignored directory,
`art/raw/limezu-modern-interiors-free/Modern tiles_Free/Characters_free/`, which
is absent here. Normal app builds use committed images and still need no raw
pack. This phase reads the existing ZIP directly for inventory and does not
extract it, change the generator path or claim to have regenerated shipped art.

## What can be customised today

| Requested choice | Current support | What is needed next |
| --- | --- | --- |
| Complete character preset | Four selectable presets | More compatible free bases/presets for #6 |
| Body/build preset | Tied to the complete drawing | Compatible alternate bases and matching clothing frames |
| Skin tone | No independent control | Region-safe palettes or compatible authored bases |
| Face/eyes/brows | No independent control | Readable authored variants at native/game scale |
| Hairstyle | Tied to each source base | Separate compatible hairstyles or new presets |
| Hair colour | Two baked-in palette directions | Region ownership/masks and approved colour ramps |
| Facial hair/marks | No independent control | Compatible licensed detail artwork |
| Clothes/shoes | Fixed, with one baked-in top recolour | Masks for colours or real modular pieces for shapes |
| Accessories | No independent control | Directional attachment/overlap artwork and rules |
| Detailed face/body sliders | Deferred | Separate [future research #63](https://github.com/suryaansh2002/pocket-home/issues/63) |

## Alignment and identity path to preserve

[`Avatar.ts`](../frontend/src/game/entities/Avatar.ts) uses bottom-centre sprite
origin `(0.5, 1)` at world `(x, y + 8)`. The ring is 18 x 8 at `(x, y + 6)`;
the name label uses bottom-centre origin at `(x, y - 24)`. Sprite depth is world
`y`, ring depth `y - 0.5`, label depth `10000`. Do not move these anchors when
comparing new bases. Idle loops at 6 fps; run loops at 12 fps. Movement stays
56 world pixels/second regardless of artwork. Rendering uses nearest-neighbour,
rounded positions and camera zoom `max(0.5, min(width/256, height/192))`.

```mermaid
flowchart TD
    A[Settings: pick character ID] --> B[Save own profile and refresh session]
    B --> C[RoomView updates your Avatar]
    B --> D[RealtimeBridge rebuilds presence identity]
    D --> E[Partner presence selects their Avatar sheets]
    B --> F[Offline snapshot keeps profile and members]
    C --> G[Stable IDs select existing idle/run sheets]
    E --> G
```

Integration points: [Settings](../frontend/src/features/settings/SettingsScreen.tsx),
[session](../frontend/src/data/session.ts),
[RealtimeBridge](../frontend/src/data/RealtimeBridge.tsx),
[presence transport](../frontend/src/data/realtime.ts),
[presence type](../frontend/src/data/live.ts),
[RoomView](../frontend/src/features/room/RoomView.tsx),
[scene loading](../frontend/src/game/scenes/RoomScene.ts),
[picker icon](../frontend/src/ui/CharacterIcon.tsx) and
[offline snapshots](../frontend/src/data/offline.ts).
Later creator/wardrobe implementation needs a versioned appearance description
through that path. No profile schema, presence payload or cache version changes
are part of this checkpoint.

## M1 checklist and checks

- [x] Identify current IDs, bases, animation frames, timings and alignment.
- [x] Inventory all 33 local source PNGs and eight shipped PNGs with hashes.
- [x] Match embedded licence to the retained permission record.
- [x] Produce native/picker-scale references, all-frame sheet and motion reference.
- [x] Map requested creator features to current support or missing artwork.
- [x] Map profile/presence/offline integration points from source.
- [x] Check deterministic regeneration and Python style; inspect both PNGs.
- [ ] User review of visual baseline and compatibility requirements.

Reproduce using the existing Pillow 13.0.0 art environment, from the repo root:

```powershell
art/raw/.venv-art/Scripts/python.exe frontend/scripts/review_character_baseline.py
art/raw/.venv-art/Scripts/python.exe frontend/scripts/review_character_baseline.py --check
backend/.venv/Scripts/python.exe -m ruff check frontend/scripts/review_character_baseline.py
backend/.venv/Scripts/python.exe -m ruff format --check frontend/scripts/review_character_baseline.py
```

The script writes only the four review artifacts under `docs/issue-5/`; `--check`
writes nothing. It rejects an unexpected source archive, changed embedded
licence, wrong output dimensions or empty shipped frame. Image hashes in the
inventory pin the exact review outputs. No app tests, browser/Docker services,
physical-device tests or full pre-PR gate were run for this offline checkpoint.

Next: Phase 2 scouts candidate sets, records actual free-tier terms and missing
frames, and presents a shortlist. The user's request to scout authorizes that
research; it does not record acceptance of the baseline or select new game art.
