# Issue #3 Phase 1: furniture poses and sound review

Date: 2026-11-03. Branch: `feature/3-furniture-rotation`.
Approved plan committed/pushed as `7d11889`.

**Foundation implementation and starter art/sound direction are accepted.**
On 2026-11-04 the user authorized committing/pushing current work and requested
additional art/audio scouting on this branch. [Audio review 2](ISSUE_3_AUDIO_REVIEW_2.md) supersedes the
initial audition below with 69 balanced WAV options after the user reported
inaudible candidates and requested more variety. The user authorized opening the local
preview; opening it is not approval of the palette or proof of physical-device
audio. Do not begin Phase 2 until the review checkpoint is accepted.

## 1. Real furniture views

![Native rose and grey sofa facings](issue-3/sofa-facing-review.png)

Two existing catalogue pieces have genuine matching front, left, back and right
drawings in the already-downloaded Bitglow kitchen/living pack:

| Existing item | Base / back footprint | Side footprint | Native view set |
| --- | --- | --- | --- |
| `sofa_cozy_rose` | 3 x 2 | 2 x 3 | Four views |
| `sofa_cozy_grey` | 3 x 2 | 2 x 3 | Four views |

The [candidate manifest](issue-3/facing-candidates.json) records the archive
hash, exact crops, author, permission record and angle convention. The review
builder verifies both base crops against the committed production atlas. It
enlarges native crops with nearest-neighbour sampling; it never spins/mirrors a
bitmap to invent a facing. Existing item IDs, prices and starter grants stay intact.

These are proposed additions to the existing item entries, not new purchases.
The catalogue only gains types in Phase 1. No production facing metadata/sheet
or Rotate control is activated in Phase 1. The user accepted these two sofa sets;
all-furniture coverage still requires matching views for each additional item.
This contact sheet is source-art
evidence, not a Phaser rendering or room-collision acceptance result.

The bathroom fixture sheet has no matching turned bathtub set suitable for the
current base item. Office and armchair candidates were inspected but are not
adopted: ambiguous variants/accessories should not be treated as verified views
of the same owned object. A broad multi-facing collection remains issue #10.

## 2. Shared pose foundation

Added `Rotation`, `ItemFacing` and optional `CatalogEntry.facings`, plus the pure
[`itemPose.ts`](../frontend/src/game/itemPose.ts) helper:

```mermaid
flowchart LR
    Entry["Furniture + supported native views"] --> Pose["Resolve direction and flip"]
    Pose --> Image["Native drawing and sheet"]
    Pose --> Footprint["Correct floor rectangle"]
    Pose --> Offset["Clockwise tile offset, then horizontal flip"]
```

- Cycle only supplied angles; a base-only item remains at zero.
- A quarter turn swaps footprint dimensions. Flip does not reset direction or
  change the footprint. Alternate views inherit the base sheet unless overridden.
- Reject invalid/unsupported modern angles and malformed art/footprints. Legacy
  missing-field defaults will be handled at the data boundary in later phases.
- Return independent values; do not mutate shared catalogue metadata.
- Test every existing placeable item at zero to protect its current drawing,
  sheet and footprint, plus partial facing sets, non-square turns, flip order,
  invalid poses and tile-offset coverage.

The renderer/placement consumers are intentionally connected in Phase 4 after
the database and audio foundations. No item position/direction is saved by this step.

## 3. Sound palette and action ownership

Open the [local review page](issue-3/sound-palette.html) in a browser. The same
page shows the sofa sheet. It has volume and Stop controls, starts no sound on
load and uses no server, Docker, microphone or external scripts. **Close its tab
to stop it.** The first preview used 30%; revision 2 uses balanced WAVs at a 35%
comparison level. The app default and mix remain subject to review.

Moved the seven existing recipes unchanged into
[`soundPalette.ts`](../frontend/src/lib/soundPalette.ts), shared by the existing
engine and generated preview. Prepared **16 new candidates** (23 total):
selection, move, rotation, flip, store, room transition, pet opening, feeding,
card flip, match, mismatch, win, draw, loss, neutral completion and a quiet step.

The module also defines **27 typed semantic cues** with timing and priority.
No new game sound caller, preference, master gain or engine policy is enabled
yet. Lifecycle hardening belongs to Phase 3; gameplay wiring belongs to Phase 5.
All seven old recipes were compared against `7d11889` and match exactly.

### One owner for each logical action

| Source | Proposed owner / rule for Phase 5 |
| --- | --- |
| Furniture selection / draft | Edit action, only after a valid changed selection/preview |
| Furniture place/drag/rotate/flip/store | Initiating edit action after confirmed save; no Realtime echo |
| Room/panel/pet opening | Local state transition; no repeated redraw cue |
| Buy/feed/hatch/post/nudge | Initiating feature's confirmed result |
| Photo reaction | Local accepted tap acknowledgement; not a persistence promise |
| Memory Match | Component owns card/match/mismatch; GamesSheet owns final round result, suppress redundant final-card celebration |
| Tic-tac-toe | Component owns accepted move or one final outcome; current RPC does not return an explicit award, so do not invent a coin award from status/balance |
| Word Guess | Component owns accepted submission or one terminal result; use returned `awarded` for any reward variant, not `solved` alone |
| Score-game submission | GamesSheet owns result/confirmed award; practice/queued paths use neutral completion, never a coin promise |
| Wallet display / partner or reconnect update | Visual update only; remove global sound after confirming action coverage |
| Local walking | Scene movement-distance adapter; no remote/pet interpolation sound |

All three current registered games were inspected: Memory Match, tic-tac-toe and
Word Guess. Recheck on integration if the registry changes. Photo post rewards
are database-triggered and the post result does not contain an awarded amount;
keep its post confirmation rather than assuming every upload earned coins.
Quest post/streak awards and game awards are the current earned-coin paths;
initial balances, partner rewards and refreshes are not new local user actions.

### Candidate engine defaults for the Phase 3 review

These are concrete starting points for review, **not implemented or approved
listening results**. Tune them after audition; exact values are not gameplay rules.

| Setting / budget | Candidate |
| --- | --- |
| Effects volume | Not agreed; revised audition uses 35% only for comparison; preserve existing Sound Effects choice |
| Footsteps | Off by default; low-volume recipe when explicitly enabled |
| Active/scheduled sound sources | At most 12 across oscillators and buffers; skip/evict quiet cues before important feedback, admit a whole cue or skip it |
| Selection / repeated rejection spacing | At least 80 ms / 250 ms respectively |
| Footsteps | At least 0.75 local tile travelled and 180 ms between steps; reset on teleports/scope changes |
| Duplicate tracking | Up to 256 local operation IDs, expiring after 10 seconds; independent of item IDs |
| Muting/background/scene exit | Cancel active/scheduled notes; drop old cues; no replay backlog |

The provisional operation window does not replace stale-callback guards or
single-owner wiring. A very late callback must remain silent even after expiry.
Preserve visual messages and independent reduced-motion preferences. Physical
phone/PWA, headphones and interruption listening remain Phase 6 checks.

## 4. Reproducing the review artifacts

No server is needed. Ordinary app builds use committed files and need no Python.
The source contact sheet uses the installed **Pillow 12.3.0** review environment,
matching the earlier art-review tooling; production artwork export remains on
its separately pinned Pillow 13.0.0. No dependencies were installed or changed.

From the repo root:

```powershell
python docs/issue-3/build_facing_review.py
python docs/issue-3/build_facing_review.py --check
```

Requires the already-downloaded ignored Bitglow archive. From `frontend/`, with
a project-supported Node version (this run used Node 22.22.2):

```powershell
npm.cmd exec -- tsx scripts/build-sound-review.ts
npm.cmd exec -- tsx scripts/build-sound-review.ts --check
```

Both generators have a non-writing `--check` mode and use committed recipes.
The sound generator never plays audio. Request permission before opening a new
audition/preview process; the current local-file preview was explicitly approved.

## 5. Verification and remaining checks

| Check | Actual result |
| --- | --- |
| New pose tests | 23 passed |
| New palette tests | 3 passed: bounded recipes, reward/outcome semantics, generated preview matches recipes |
| Focused pose/audio/placement/render/catalogue tests | 57 passed across 7 files |
| Entire frontend suite, two workers | Initial foundation: 679/73 files; 2026-11-04 audio revision: 687/74 files |
| Typecheck / lint / format check | Passed; new preview builder included in the formatting gate |
| Catalogue/guide consistency | Passed; all 163 existing catalogue rows unchanged |
| Production build / PWA generation | Passed; Vite reports large-chunk advisory, not a failed build |
| Native crop proof | Source SHA-256 matches; both base crops match production pixels; `--check` passes |
| Sound preview generation | `--check` passes; embedded JavaScript parses; no automated playback |
| Seven legacy recipes | Exact match against approved-plan commit baseline |
| M1 review / audible quality | Starter sofa artwork and revised sound direction accepted; supplemental scouting choices await review. Physical-device listening is not claimed by automation |
| Browser automation / SQL / hosted changes | Initial foundation needed no browser; revision 2's authorized muted Chromium checked all 69 clips/buttons. No SQL/hosted changes |

Build/test commands finished. No app/test server or container was started.
Only the authorized local browser preview is left for the user; close its tab
when finished. No physical iPhone/PWA results or actual audible output are claimed.
The user authorized committing/pushing this foundation on 2026-11-04.
Additional scouting is recorded separately; Phase 2 has not started.

Next: review the [additional scouting](ISSUE_3_SCOUTING.md), then request Phase 2's
additive rotation schema/versioned placement contract when ready.
