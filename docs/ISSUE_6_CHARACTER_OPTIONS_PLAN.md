# Issue #6: more characters to choose from

Issue: [#6](https://github.com/suryaansh2002/pocket-home/issues/6).
Branch: `feature/6-character-options`.
Created on 2026-11-06 from updated main
`982f7806bebf7a333a05688692ec09fe3389366a`.

Status: all four phases authorized for one continuous implementation, testing,
screenshot and PR run on 2026-11-06. Implementation and actual-app browser
acceptance are complete; final delivery follows the clean-commit full gate. Keep all phases on
this branch and deliver one #6 PR. The latest authorization replaces the
earlier phase-by-phase review pauses.

## The simple goal

Add **four named, ready-made characters**, giving players **eight choices** in
Settings. Keep Luke, Max, Chloe and Ella, their IDs and their existing artwork.
The new choices should offer different skin tones, hair and outfits, using free
licensed art. Selecting one must work in the room, for the partner and offline.

```mermaid
flowchart LR
    A[Four existing characters] --> C[One Settings picker]
    B[Four new characters] --> C
    C --> D[Eight free choices]
```

Use four prepared Ordinary Bumblebee looks, following the user's
source preference from #5: Ari, Bea, Kai and Noor. This pack looks taller and rounder than the current art:
native room-scale acceptance is required before registering it for gameplay.
If it does not fit, return to art selection rather than cropping or stretching it.

The creator's [official page](https://ordinary-bumblebee.itch.io/customizable-character-pack)
was checked on 2026-11-06 and still lists a free CC0 pack. The selected archive,
embedded notice and exact source rows must be pinned and verified before export.

## Relationship to the previous issue

[PR #68](https://github.com/suryaansh2002/pocket-home/pull/68) is still open as of
planning. It contains the #5 research; it is not part of this main-based branch.
Its [recommendation](https://github.com/suryaansh2002/pocket-home/blob/e3d177b826a76acba6c00c7847c95c33e2b71b5c/docs/ISSUE_5_PHASE_5_RECOMMENDATION.md)
and [visual proofs](https://github.com/suryaansh2002/pocket-home/blob/e3d177b826a76acba6c00c7847c95c33e2b71b5c/docs/ISSUE_5_PHASE_3_PROOFS.md)
are review inputs, not automatically approved production code/assets.

#6 reuses only the selected eight prepared PNGs and original notice from
`e3d177b826a76acba6c00c7847c95c33e2b71b5c`, with the user's approval to complete
this narrowed plan. A hash-pinned source manifest and small production packager
preserve exact bytes, source rows and frame bounds. The research PR is not merged
here; its compositor, other samples and standalone proofs are not copied.

### Work already completed in #5

PR #68 already supplies the source shortlist/licence audit, eight composed sample
looks, 16 native sheets, exporter/helpers, room-scale proofs, art regressions and
resource measurements. **Reuse that package; do not restart scouting, redraw the
characters or build another proof/export pipeline.** Select four existing looks
for the first production release. A new art proof is needed only if the selected
look or rendering changes enough to require one.

What remains in #6 is production integration: the app registry, native-layout
loading/animation, Settings icons/grid, and real save/partner/offline behaviour.
The current main registry still contains only the original four characters.

```mermaid
flowchart TB
    A[6: Choose a complete character] --> B[Stable preset and layout foundation]
    B --> C[13: Edit person and clothes independently]
    C --> D[63: Research deeper face and body controls]
    B --> E[21 and 61: Add genuine action poses later]
```

#6 offers complete presets. The full creator/wardrobe, detailed sliders, coin
purchases and new sitting/sleeping/pat/throw artwork remain separate work.
Current facing/nodding pet feedback must continue to work with new characters.

## What the code does today

| Part | Current behaviour | Required change |
| --- | --- | --- |
| Character list | Four IDs, names and file basenames in `characters.ts` | Append reviewed IDs; retain the original entries |
| Room loader | Assumes all sheets use 16x32 cells | Read each family's layout and asset paths |
| Avatar animation | Assumes six frames per direction and 6/12 FPS | Read frame count/rate from the same description |
| Settings image | Assumes 16x32 and the legacy down-facing frame | Read the correct native size and frame offset |
| Settings grid | Four columns even on small phones | Two columns on phones; four where cards fit |
| Saved selection | `profiles.character_key` and existing presence/snapshots | Reuse the same stable key path |
| PWA | PNG assets are already included by the precache glob | Verify new sheets are included and work after update/offline reload |

Verified integration points:
[registry](../frontend/src/game/characters.ts),
[loader](../frontend/src/game/scenes/RoomScene.ts),
[Avatar](../frontend/src/game/entities/Avatar.ts),
[picker image](../frontend/src/ui/CharacterIcon.tsx),
[Settings](../frontend/src/features/settings/SettingsScreen.tsx),
[presence](../frontend/src/data/live.ts),
[realtime](../frontend/src/data/realtime.ts),
[offline data](../frontend/src/data/offline.ts),
[PWA configuration](../frontend/vite.config.ts).

## Design: reuse the prepared artwork

Select four of #5's already composed looks and retain their versioned recipes,
source fingerprints and existing export helpers. Map the finished sheets to
production IDs and asset URLs; adapt the reviewed exporter only where that
production packaging requires it. Reuse the existing art tests. The game loads
finished sheets, with no runtime clothing composer or per-frame generation.

```mermaid
flowchart LR
    A[Existing 5 research package] --> B[Choose four prepared looks]
    B --> C[Map sheets to production IDs and URLs]
    C --> D[Character registry]
    D --> E[Settings images]
    D --> F[Room avatars]
```

The recipe retains source fingerprints, layer order, chosen parts and version.
Public preset IDs map to that recipe; source row numbers are not saved to player
profiles. This lets #13 later seed an editable appearance from a known preset.

Use stable IDs provisionally `char_05`–`char_08`, checking main for collisions
before reserving them. Proposed names such as Ari, Bea, Kai and Noor need review.
These are character-option labels; choosing one never renames the player.
Keep existing IDs, names, file URLs and pixel bytes unchanged.

Raw downloads stay ignored. Commit only permitted prepared art, reproducible
recipes/export tooling, fingerprints and credits. Record production adoption in
`docs/ASSETS.md` when it actually happens. Exclude the known unreviewed hair-row-6
outline discrepancy and unsupported action rows from the first catalogue.

## Design: one description used everywhere

Extend the existing registry with an artwork family and shared layout helpers.
The description resolves approved asset URLs, frame dimensions/counts, direction
order, playback rates and name offset. Settings and Phaser must use the same
data, rather than maintaining separate size/frame assumptions.

```mermaid
flowchart TB
    A[Saved character key] --> B[Look up a known character]
    B --> C[Shared artwork description]
    C --> D[Settings: correct preview frame]
    C --> E[Room: correct animation frames]
    B --> F[Unknown key: safe legacy rendering fallback]
```

| Setting | Existing family | Proposed new family |
| --- | --- | --- |
| Cell size | 16x32 | Native 32x32 |
| Frames per direction/action | Six | Four |
| Direction order | Right, up, left, down | Same normalized order |
| Idle / run rate | 6 / 12 FPS | Audition 4 / 8 FPS; review before adoption |
| Sprite feet | Bottom centre, world y + 8 | Same |
| Movement/collision/reach | Current tile rules | Same; wider art does not enlarge collision |
| Name/ring | Existing offsets | Same ring; propose name four world pixels higher |

All lookup helpers must use actual registry membership, with safe handling of
unknown, future and prototype-like keys. Asset paths come from known entries.
An appearance swap must preserve world position, facing, movement and depth.

Keep one static, bounded catalogue. Eight looks need 16 character sheets;
four legacy looks account for 384 KiB of base RGBA pixels and four proposed
native looks add 512 KiB: **896 KiB total before browser/GPU overhead**.
These are dimension-based estimates, not measured memory. Measure encoded bytes,
texture/animation counts, repeated switching and cleanup before acceptance.
A fixed eight-look preload is sufficient for this issue; #13 can design its
larger on-demand cache separately.

## Design: select, save and share

```mermaid
flowchart LR
    A[Choose a character in Settings] --> B[Preview locally]
    B --> C[Save profile]
    C --> D[Existing profile character key]
    D --> E[Your avatar]
    D --> F[Partner presence and reconnect]
    D --> G[Existing saved offline copy]
```

Use the existing owner-only profile update and refresh/realtime path. No new
table, appearance schema, migration or FastAPI endpoint is planned.

- Keep the current saved selection until the player explicitly chooses another.
  An unknown future ID may render a fallback; name/accent edits must not silently
  replace that stored ID with the fallback.
- Save failures keep the confirmed room/partner identity and show a retry message.
  Trying a card locally does not broadcast an unsaved choice.
- A modern partner sees the saved choice, including after reconnect or late join.
  An older cached client may show its existing `char_01` fallback for an unknown
  new ID; it cannot display artwork it does not contain.
- Keep snapshot readers/schema compatible. The saved key and versioned PNGs must
  reopen offline; missing assets must fall back safely. Saving remains disabled
  offline, following the existing app policy.
- Preserve versioned asset URLs and the prompt-before-update PWA behaviour.
  Do not force a mid-session reload to enable the new choices.

## Design: the phone picker

Show a scrollable grid of eight cards: **two columns on a small phone**, four
where the available card width fits the native preview and text. Put both art
families in equally sized preview boxes, with a common feet line and no pixel
stretching. Use real names, visible selection and accessible radio behaviour.

Support touch, keyboard focus/arrow selection and screen readers. Previews stay
static; retain the app's sound and motion preferences. Save remains reachable
through normal vertical scrolling, including short screens and iOS safe areas.
Do not add a horizontal carousel, auto-changing selection or mandatory first-login
editor. Display name and accent remain separate settings.

## Implementation phases and checkpoints

| Phase | Work | Milestone and review |
| --- | --- | --- |
| 1: reuse and select | Review #5's existing boards and choose four prepared looks; agree production IDs/names/settings; synchronize with the reviewed research once merged | **M1:** exact reused looks, recipes and provenance identified; no new scouting |
| 2: integrate the renderer | Package the existing sheets; define shared layout/URL helpers; adapt loader, Avatar and icons; add tests for the new production contracts and preserve original assets | **M2:** both artwork families render correctly; choices stay unregistered until the picker is ready |
| 3: enable the picker and save path | Append the four registry entries and responsive Settings UI together; verify saved selection, failures, unknown-key preservation, partner refresh and offline assets | **M3:** eight choices work end to end on phone-sized screens |
| 4: acceptance and one PR | Check rooms/pets/reconnect/PWA/resource cleanup; update guide/credits/spec; record device gaps; run the approved full local gate on a clean final commit and raise one PR when requested | **M4:** complete production evidence and review package with exact SHA/results |

```mermaid
flowchart LR
    A[1: Reuse four prepared looks] --> B[2: Integrate the renderer]
    B --> C[3: Enable the picker and saving]
    C --> D[4: Verify and raise one PR]
```

Add focused integration tests during implementation; retain #5's existing art
regressions rather than duplicating them. The last phase assembles end-to-end
evidence, not another research spike.
Do not register new production IDs before both renderer and picker can handle
them. Keep intermediate checkpoints usable and distinguish test/proof entries
from the production registry.

## Checks that define the finished result

| Area | Required evidence |
| --- | --- |
| Art | Four accepted new looks; eight reproducible PNGs; complete idle/run directions; alpha/order/bounds; source/recipe fingerprints and credits |
| Registry/layout | Stable original IDs/URLs; correct native offsets/rates; unknown/prototype keys safely fall back; no arbitrary asset-path lookup |
| Rendering | Both families at the same world feet/depth; name clearance; switching preserves movement/facing; pet-facing feedback remains correct |
| Picker | Eight labelled accessible choices; phone/landscape fit; selection and keyboard behaviour; save failure and unsaved preview do not change the confirmed identity |
| Shared/offline | Partner/late join/reconnect sees saved choices; known legacy selections survive; future IDs are not silently rewritten; offline update/cache and missing-asset fallback work |
| Resources | Fixed prepared asset set; no per-frame generation; repeated Settings/room/identity changes do not grow retained textures/listeners or leave orphaned games |
| Delivery | Guide/asset/spec notes match actual delivery; sequential Chromium/WebKit evidence; physical iPhone results recorded separately; full local gate on final clean SHA; one #6 PR |

Ask before browser servers, Docker or an interactive preview. Cap unit workers
at two, run database stacks and browser engines sequentially, and stop owned
services afterward. Hosted Actions stays disabled under the standing rule;
the full local pre-PR gate is required before any PR. No services are needed
for this planning checkpoint.

## Tracker

- [x] Confirm #6 is the next character issue and inspect its acceptance criteria.
- [x] Update local main and create/switch to a new branch directly from it.
- [x] Inspect current registry, rendering, Settings, save/offline and PWA paths.
- [x] Prepare this design, phase breakdown and final checks.
- [x] User accepts the narrowed plan and authorizes all four phases, tests and PR.
- [x] Remove duplicated research/exporter work from this plan after scope review.
- [x] Phase 1 / M1: four existing looks and their production mapping selected.
- [x] Phase 2 / M2: production layout/render integration verified.
- [x] Phase 3 / M3: eight-choice picker and existing save path verified.
- [x] Phase 4 implementation: actual-app acceptance, screenshots and review docs prepared.
- Final M4 delivery: the exact clean-commit full gate, cleanup and one PR are
  recorded in the gate receipt and PR description after this evidence commit.

Keep actual results and artifact links here or in linked phase reports as work
progresses. Planning is not artwork approval, implementation or device testing.

## Implementation record

### Phase 1: selected production mapping

| Stable ID | Name | Existing prepared source |
| --- | --- | --- |
| `char_05` | Ari | `ari-everyday` |
| `char_06` | Bea | `bea` |
| `char_07` | Kai | `kai` |
| `char_08` | Noor | `noor` |

All eight PNGs are copied unchanged from the pinned #5 commit. Their original
paths remain under `frontend/art/wardrobe-spike/generated/` for compatibility
with a later research merge. The selected manifest records exact source rows,
hashes and bounds. No new art or second compositor was created. See
[asset adoption](ASSETS.md#issue-6-four-prepared-character-presets).

### Phases 2 and 3: implemented and verified

The loader, Avatar and icon use shared native dimensions, frame ranges and
timing. Feet/depth remain unchanged; new labels are four world pixels higher.
Unknown or missing character sheets render Luke without rewriting profile data.
The eight-choice grid uses native radio inputs with arrow-key support, equal
96x96 preview boxes, explicit save and disabled save offline. Failed saves keep
the draft and confirmed identity. Name/accent-only edits omit `character_key`
unless the user explicitly chose a look. Busy saving blocks duplicate submissions.

Offline checks: **908 frontend tests in 96 files**, **12 art tests**, typecheck
and production/PWA build passed. These include selected-source integrity,
stale-output detection, frame bounds, exact legacy URLs, prototype-safe fallback,
direction timing, family swaps during movement, cleanup, keyboard selection,
failed-save retry and future-key preservation. A first art command used the
default Python with a different Pillow version; rerunning in the pinned art
environment passed. Actual-app browser screenshots and targeted results are
recorded in [acceptance evidence](ISSUE_6_ACCEPTANCE.md).

### Phase 4: actual-app acceptance and final delivery

Actual-app tests cover every new preset on both players, mobile/desktop
grid fit, reconnect, bounded textures/animations, movement and production offline
cache/snapshot behaviour. The user approved temporary services on 2026-11-06.
The first run exposed covered radio inputs; full-card native hit targets fixed
that issue. [Acceptance evidence](ISSUE_6_ACCEPTANCE.md) includes the actual-app
screenshots, recovery check and physical-device limits. Commit the final tree,
run the full local gate on that exact clean commit, push and open one PR closing #6.
The first full gate passed stages 1–18 but hit a Docker port collision before
browser startup. The [acceptance notes](ISSUE_6_ACCEPTANCE.md#full-gate-infrastructure-correction)
record reuse of #68's small harness corrections and 12 backend regressions.
The final full gate must pass on the resulting clean commit.
Keep final gate SHA/results in its ignored receipt and PR description, so
recording the receipt does not invalidate the tested commit.
