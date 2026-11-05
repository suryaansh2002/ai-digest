# Issue #3: sound review revision 2

Date: 2026-11-04. Same branch: `feature/3-furniture-rotation`.

Historical 69-clip review, committed/pushed as `ac64a6d`. The linked interactive
page now includes [additional scouting](ISSUE_3_SCOUTING.md) (90 total options).
The 69-clip level/browser records below remain from this earlier run; the new
clip-level manifest is `issue-3/sound-scout-levels.json`.

The user accepted the artwork, asked whether it applies to every furniture item,
and reported that new sound candidates plus placement/pop were inaudible. They
requested more distinct sounds and more pet, movement and interaction options.
**The two sofa sets and revised sound direction are accepted.** On 2026-11-04
the user praised the sounds, authorized commit/push and requested additional
artwork/audio scouting. Exact per-action alternatives can be selected during wiring.

## Furniture coverage

The shared pose helper applies to all placeable furniture. The starter art set
contains two existing sofas, each with four verified native views. Other items
retain their current view/Flip until matching artwork is available. Broad art
coverage remains issue #10. Accepting these sofas does not imply every catalogue
item now has alternate drawings or a Rotate button.

## What changed in the audition

Open [sound review 2](issue-3/sound-palette.html) in the browser. Click the
**speaker test** first, then compare by category or search. Stop and volume
controls are at the top. Download the selected WAV if useful. Close the tab to
stop the preview; there is no server or Docker stack to shut down.

The previous preview multiplied already small oscillator levels by 30% volume.
Its soft/short waveforms, particularly low footsteps, produced very low output.
An offline Web Audio measurement reproduced that low signal; it does not establish
the user's exact device/output failure. Physical listening is still their check.

The revised page plays pre-rendered PCM16 WAVs through one native audio element,
balances review levels and shows actual playback/error status. It needs no live
AudioContext unlock/scheduling to audition a clip. A speaker reference, WAV
download, search and an expandable previous palette make comparison easier.
Nothing autoplays or loops; clips remain short. The starting **35% preview
level** is for audition, not an approved game-volume setting.

| Review group | Options |
| --- | --- |
| Furniture | Wooden knock / cushioned placement, slide, ratchet rotation, flip swish, inventory rustle |
| Menus/reactions | Dry click / glass tick, audible bubble / pluck pops, panel open/close, heart sparkle, friendly nudge knock |
| Movement/rooms | Wood/tile/carpet/grass steps and two room-transition options |
| Pets | Dog, fox, frog, owl, squirrel and doe stylized greetings; happy response; crunch/munch feeding; crack-and-sparkle hatch |
| Photos/shop | Shutter, shutter-plus-chime, register/bell, reward sparkle |
| Games | Paper card flip, match, mismatch, win, draw, loss, neutral completion |
| Community alternatives | Aj_ bird/night-bird/frog synthesized cues, CC0 |
| Previous comparison | All 23 previous recipes rendered at a comparable review level |

There are **69 clips**: 42 new original options, 23 previous references, three
community alternatives and one speaker test. This is a choice library, not a
proposal to ship every sound or play several for one action. The HTML is about
1.3 MB; the three credited source WAVs total about 164 KB. No new dependency or
production download was introduced.

The procedural choices vary texture, pitch contour and rhythm: filtered-noise
impacts/rustles, swept bubbles/voices, clicks, hoots and short harmonic phrases.
They are not just the same beep at different notes. Animal voices are stylized
game effects, not claims of realistic wildlife recordings.

## How these fit the game

```mermaid
flowchart LR
    Tap["Deliberate pet tap"] --> Species["Choose the species greeting"]
    Species --> One["One cue through shared audio rules"]
    Walk["Actual local walking"] --> Step["Optional quiet step, bounded cadence"]
    Step --> One
    Save["Confirmed furniture/game result"] --> Result["Distinct result cue"]
    Result --> One
```

- Pet colour variants reuse their base species sound. A pet tap uses one voice
  or the generic greeting; do not stack a panel tick and animal cry. Feedback is
  triggered by deliberate interactions, not every animation/mood update.
- Feed/hatch can use one combined effect. No new petting, drinking, sleep,
  independent door or garden mechanic is introduced by an audition button.
- Footsteps remain optional/off by default and follow actual local movement.
  Material choices are audition alternatives; automatic per-room floor mapping
  is not claimed implemented. Grass is a future garden option.
- Keep existing one-owner, no-Realtime-echo and confirmed-reward rules. Coin
  sounds do not replace win/draw/loss semantics or imply an unconfirmed award.
- After selection, Phase 3 can support both oscillator recipes and cached decoded
  short WAV buffers through **one AudioContext/master gain/voice budget**. Review
  assets are not a second game engine. Load/cache only the adopted set and precache
  those files for offline use; do not ship the whole audition page/library.
- Phase 5 connects the accepted sound IDs to existing interactions. Engine mute,
  background cleanup, cooldowns, failures and lifecycle work remain in Phase 3.

## Verification performed

The user explicitly authorized a temporary headless Chromium audio check. It
used local files, `--mute-audio`, one browser and no app/database/server. All
resources were closed in `finally`; no sound was output to the speakers.

| Evidence | Result |
| --- | --- |
| Actual decoded audio, not only recipe metadata | All 69 clips decode; finite nonzero output; peak <= 0.721 and RMS > 0.055 before preview volume |
| Real preview buttons | All 69 started native playback and advanced the playhead |
| Lifecycle/feedback | No autoplay; mute/Stop; visible playback refusal; search all passed |
| Layout | 390px viewport has no horizontal overflow; desktop/phone screenshots captured |
| Old quiet cues | Compared exact old Web Audio scheduling at 30% with revised rendered comparison at 35% |
| New regression tests | 8 tests cover real PCM audibility, roundtrip WAV decoding, deterministic/distinct output, bad/silent inputs and source fingerprints |
| Entire frontend suite | 687 tests passed across 74 files, with two workers |
| Lint / typecheck / format / production build | Passed; existing large-chunk build advisory remains |
| Artifact reproduction | All 69 generated WAV previews and measured-level records pass `--check` |
| Production audio | Existing seven recipes/callers remain unchanged; revised review candidates are not wired into the app |
| Physical speaker/iPhone listening | Pending user review; digital playback/PCM tests do not establish perceived quality |

Actual browser evidence: [results](issue-3/sound-review-browser.json),
[per-clip levels/hashes](issue-3/sound-review-levels.json),
[desktop](issue-3/sound-review-desktop.png), [phone](issue-3/sound-review-phone.png).
The balanced place/pop reference outputs measure about 23/25 dB higher RMS than
the old review scheduling at the two stated slider levels. This is a measured
review comparison, not a production volume change or acoustic loudness claim.

Rebuild/check from `frontend/`:

```powershell
npm.cmd exec -- tsx scripts/build-sound-review.ts
npm.cmd exec -- tsx scripts/build-sound-review.ts --check
npm.cmd test -- --maxWorkers=2 tests/audio-review.test.ts tests/sound-palette.test.ts
```

Only with process permission:

```powershell
npm.cmd exec -- tsx scripts/check-sound-review.ts
```

## Sources explored

The [Aj_ creator submission](https://opengameart.org/content/birdcricketfrog-and-mosquito-sounds)
identifies the creator, synthesis method and CC0 licence. Selected original WAVs,
fingerprints and modification notes are in
[`frontend/art/audio-review/`](../frontend/art/audio-review/README.md).

Kenney's official [Interface Sounds](https://kenney.nl/assets/interface-sounds),
[RPG Audio](https://kenney.nl/assets/rpg-audio) and
[Impact Sounds](https://kenney.nl/assets/impact-sounds) listings identify CC0 and
offer UI/foley/footstep choices. Their direct downloads returned HTTP 403 in this
environment, so none of those files are included or claimed auditioned. Original
project-made options and the small accessible Aj_ pack supply this revision.

Current checkpoint: user approved the sound direction and authorized committing/
pushing current work. Scout additional artwork/actions on this branch. Phase 2
implementation remains a separate next action.
