# Issue #5 Phase 2: free character set scouting

Source pages checked: 2026-11-05. Branch: `feature/5-wardrobe-sprite-research`.

Status: shortlist reviewed by the user, who selected Ordinary Bumblebee for
investigation and authorized Phase 2. Its
[archive audit](ISSUE_5_PHASE_2_BUMBLEBEE.md) is complete, including embedded CC0
evidence, frame/layer counts and remaining gaps. Other packs remain page-checked
alternatives. The user authorized proceeding from M2 into
[Phase 3 visual proofs](ISSUE_5_PHASE_3_PROOFS.md), now prepared and awaiting user
visual acceptance. No candidate is registered or adopted for gameplay.

## Recommended order to investigate

| Priority | Free set and primary source | Useful choices / animations advertised by its creator | Terms checked on the primary source | Fit and next check |
| --- | --- | --- | --- | --- |
| 1 | [Customizable Character Pack — Ordinary Bumblebee](https://ordinary-bumblebee.itch.io/customizable-character-pack) | 32x32; five skin colours, five hairstyles in five colours, four eye colours, 53 clothing options. Eight actions including idle, walk, run and interact, all four directions | Creator explicitly identifies CC0 | Strongest modular lead. Preview looks like small, colourful, large-headed characters; compare proportions with LimeZu. Body-build variants are not established. Inspect actual layers, direction/frame order, edge pixels and every selected action |
| 2 | [3 Free Pixel Characters — Kettoman](https://kettoman.itch.io/free-pixel-characters-pack-32x32) | Three finished 32x32 top-down characters, four-direction idle/walk | Personal/commercial use; no standalone redistribution or asset-pack resale | Good extra-preset lead for #6, not an independent wardrobe. Preview has contemporary clothes and relatively slim figures. Check native silhouettes, animation counts, idle timing and embedded modification terms |
| 3 | [Customizable Characters — schwarnhild](https://schwarnhild.itch.io/customizable-characters-top-down-32x32) | **12 free premade NPCs**, four-direction idle/walk. The modular sheets list four-frame idle/walk, but the exact free NPC layout needs inspection | Game use/editing permitted; no standalone redistribution/resale. AI training prohibited; AI-assisted derivative/public-sharing restrictions also apply | Useful preset variety. Preview shows varied hair, hats, skin and clothing. **Modular pack is paid**: do not count the advertised modular parts as free. Review terms before any preparation workflow |
| 4 | [PIPOYA FREE RPG Character Sprites 32x32](https://pipoya.itch.io/pipoya-free-rpg-character-sprites-32x32) | 64 finished human/monster characters; four-direction walking; some have skin variants | Personal/commercial use and editing permitted; no standalone redistribution/resale | Largest preset pool found here, with a stronger fantasy/chibi look. Dedicated animated idle is not established. Check native frame counts, meaningful human choices, modern-room fit and free generator-data terms separately |
| 5 | [Universal LPC generator](https://liberatedpixelcup.github.io/Universal-LPC-Spritesheet-Character-Generator/) / [maintainer README](https://github.com/LiberatedPixelCup/Universal-LPC-Spritesheet-Character-Generator#licensing-and-attribution-credits) | Modular bodies, heads, hair, clothing and accessories; substantially more character-building freedom | Individual art has its own licence/credits. Available licence families include CC0, CC-BY, CC-BY-SA, OGA-BY and GPL; the software licence does not license every artwork | Larger-style fallback: the documented standard is 64x64, and not all pieces cover newer actions/bases. Pin an exact source revision and selected layers with generated credits before a proof. Never call the whole catalogue CC0 |

These priorities are our research judgement, not creator promises of a drop-in
fit. No candidate has passed the all-direction/game-scale acceptance gate.
Ordinary Bumblebee's available choices address skin/hair/eyes/outfits, but do
not establish the requested range of body or face-shape presets. That remains
an explicit gap to check, separate from the advanced sliders deferred to
[#63](https://github.com/suryaansh2002/pocket-home/issues/63).

## Visual review links

The **unchanged creator preview** below is retained for the CC0 Bumblebee lead;
it is a promotional reference, not an exported/tested character combination.

![Ordinary Bumblebee creator preview](issue-5/scouting/bumblebee-preview.png)

For other candidates, use the creator's own previews. Restricted-source images
remain in ignored local research files, not new committed sprite packs:

- [Kettoman three-character preview](https://img.itch.zone/aW1nLzI0MjIyMDQxLnBuZw==/original/5KYK6h.png)
- [schwarnhild free NPC preview](https://img.itch.zone/aW1nLzI1NDc1MDMwLnBuZw==/original/eklzyw.png)
- [Pipoya preview](https://img.itch.zone/aW1nLzI0NzI4MTQucG5n/original/Ya0NFV.png)
- [LPC live generator and its preview controls](https://liberatedpixelcup.github.io/Universal-LPC-Spritesheet-Character-Generator/)

Bumblebee, Kettoman, schwarnhild and Pipoya promotional images were visually
inspected. These are not native-size room comparisons or tests of every action.
LPC is assessed from its generator/maintainer documentation at this checkpoint;
no selected LPC appearance has been rendered or visually approved here.

## Useful action-art lead

[Kettoman's free character base](https://kettoman.itch.io/free-pixel-character-base-pack-32x32-top-down-farmer-animations)
advertises 32x32 idle/walk, pickup and watering in four directions, but petting
in **one direction only**. The creator permits personal/commercial use and
appreciates credit. This may inform later #61 artwork research, but it does not
provide four-direction petting for the current four characters or a complete
wardrobe. Exact modification terms and frame mappings need archive inspection.

## Sources screened out or held

| Source | Finding |
| --- | --- |
| [Cozy People — shubibubi](https://shubibubi.itch.io/cozy-people) | Attractive modular style, but the free tier includes left/right walking only with a small clothing subset; non-commercial terms apply. Fails our free four-direction coverage requirement. Do not confuse paid features with the demo |
| [Sprout Lands — Cup Nooble](https://cupnooble.itch.io/sprout-lands-asset-pack) | Free basic tier has simple character animations and non-commercial-only terms with credit. The page explicitly assigns its six-action/four-direction claim to premium; free coverage is not established. Hold, not accepted |
| [12x16 Top Down NPCs — 5yvalia](https://5yvalia.itch.io/rpg-type-retro-top-down-npc-sprites) | Genuinely CC0 modular-like city characters with simplified cardinal walking. Four-colour 12x16 style is a substantial visual departure; animated idle is not established. Lower priority for this game's continuity |
| [Modular Character Creator 16x32 — Leckie](https://leckie1989.itch.io/modular-character-creator-16x32) | Relevant feature list, but the base kit requires payment. Excluded from the free shortlist; no purchase or download |

## What must happen before accepting a candidate

```mermaid
flowchart LR
    A[Free listing and creator terms] --> B[Inspect the exact free archive]
    B --> C[Verify layers, frames, sizes and credits]
    C --> D[Review shortlist and gaps]
    D --> E[Phase 3: make comparison proofs]
    E --> F[Later decision on game integration]
```

1. Obtain only the intended free download, preserving its archive hash, creator,
   filename/version and embedded terms. No executables or generator installers
   need to run merely to inspect PNGs and text. For Pipoya, inspect image/data
   archives separately from the downloadable program.
2. Establish actual visible body width/height and transparent margins. A 32x32
   canvas may contain a smaller figure, but it is not automatically compatible
   with today's 16x32 frames. Do not shrink/crop away features to force a match.
3. Record idle/move frame counts and direction order. Different four/eight-frame
   cycles need a deliberate adapter or animation metadata change; duplicating
   frames does not create genuinely new animation. Do not label a walk or static
   hold as a supplied six-frame run or animated idle.
4. Verify each chosen body/hair/clothing/action combination and retain credits.
   Generic "interact" does not prove sit/sleep/pat/throw coverage.
5. Revisit attachment points, feet alignment, ring/name position and overlaps in
   the later comparison proof. Keep current four IDs and game assets unchanged.
6. Review the shortlist before Phase 3 preparation. Archive/source uncertainty
   stays explicit; no unresolved candidate is selected as production art.

## Evidence and checkpoint

- [x] Check current creator/maintainer pages, separating free and paid tiers.
- [x] Identify five useful candidates and record limitations/rejections.
- [x] Inspect four creator previews and retain one unchanged CC0 preview.
- [x] Record the inspection date and observed preview/page fingerprints in the
  [scouting evidence](issue-5/scouting/source-evidence.json).
- [x] User selected Ordinary Bumblebee as the preferred research candidate.
- [x] Inspect its exact free archive, embedded permission and layer layout.
- [x] Record its actual frame counts, source fingerprint and native-size implications.
- [x] M2: user authorized comparison proofs for Bumblebee; no other pack adoption.

Source-page facts above are paraphrased from the linked primary sources; style
fit, priority and integration effort are our inferences. No assets were installed
in the app, no new character IDs were added and no preview/test services started.
Transient itch.io rate limits were not bypassed; an ordinary later page retry
succeeded for Bumblebee. The retained evidence distinguishes a primary-page
check from a verified complete archive.
