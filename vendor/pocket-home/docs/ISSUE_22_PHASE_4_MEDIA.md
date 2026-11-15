# Issue #22, Phase 4: TV, music and piano

**Phase 3 approved and pushed as `a5993bb`; Phase 4 implemented for Review C.**
Same `feature/22-shared-object-interactions` branch and eventual PR. The user approved Review C and requested committing/pushing Phase 4 and
Phase 5 implementation, preserving completed checks and resource efficiency. Targeted verification is complete within the limits below; Review C is approved; Phase 5 is authorised.

[Screenshot and sound gallery](issue-22/phase-4/index.html) ·
[Original asset recipes, sizes and hashes](issue-22/phase-4/assets.json) ·
[Verification record](issue-22/phase-4/validation.json) ·
[Overall tracker](ISSUE_22_INTERACTIVE_OBJECTS_PLAN.md)

## What you can review

| New object | Coins | Footprint | Interaction |
|---|---:|---|---|
| Walnut TV | 120 | 2×2 | Shared ON/OFF; Aquarium, Cosy scenery and Little programme channels |
| Oak record player | 90 | 2×2 | Shared ON/OFF; Calm, Playful and Evening tracks; explicit listening on this phone |
| Little upright piano | 160 | 3×2 | Tap or C/E/G buttons for local notes and short key feedback |

These adopt the prices, footprints, original pixel drawings, channel frames and
sound compositions approved in Phase 1. Native front and horizontal flip are
supported; sideways views remain unavailable. No new character artwork, source
download, plugin, licence or dependency is needed. Existing items/prices stay
unchanged. The generated catalogue/guide now contain 167 rows, including the
three additions and their server-validated capabilities.

```mermaid
flowchart LR
  Choice[Choose channel or track] --> Save[Confirmed shared state]
  Save --> Both[Both partners see the selection]
  Save --> Offline[Retained in confirmed v5 copy]
  Listen[This phone taps Listen here] --> Ready[Sound available and gesture unlocked]
  Ready --> Local[One local music loop]
  Both --> Silent[Other phone remains silent]
  Stop[Stop listening or leave] --> End[Stop sources and invalidate intent]
```

Selecting a channel/track while OFF leaves it OFF. Turning the player ON alone
never plays music. **Listen here** creates local consent; **Stop listening**
does not switch shared power off. Only a phone already listening follows a
confirmed track change. Listening to another player replaces the local player,
leaving both shared power states alone.

If a first tap needs decoding/unlocking, it prepares sound and shows **Sound ready
— tap Listen here**. It never starts later without that second gesture. Confirmed
track changes on an already-listening phone may prepare and replace its track;
generation, view, audio scope and state-revision checks reject obsolete work.

Leaving the room/Room screen, editing, hiding the app, going offline, power OFF,
storage/removal, muting or zero volume stops listening. Returning, reconnecting,
unmuting, reload and partner updates never create new consent. Sound/volume use
the existing device preferences; reduced motion does not mute sound.

Piano notes are short and local, without a saved note history, multiplayer
performance stream or invented seated-playing avatar pose. Note feedback does
not own walking or evict a seat. Unavailable/offline object controls remain
read only. TV channels have no programme audio.

## Small responsibilities and resource limits

- `build-object-assets.py` adopts the reviewed generator recipes into one
  22-frame, 1056×44 sheet and six WAVs. `--check` compares every output byte and
  records recipe hashes, PCM peak/RMS and sizes; no manual generated-file edits.
- `MediaEffectsLayer.ts` reuses one image per object, registers shared frames
  once and follows native position/flip/depth. TV/player use 4Hz frames and a
  bounded illumination fade; reduced motion keeps a static ON frame. Piano
  highlights expire through the scene update, without a timer. The existing
  single nearby hint now also covers eligible media objects.
- `ObjectControls.tsx` and `objectActions.ts` share confirmed state and explicit
  routing with canvas actions. Existing Interact/Rooms/Stand up access and
  scoped focus handling are retained; no sixth dock entry.
- `objectListening.ts` owns local intent/status and synchronous lifecycle
  subscriptions. Nothing about listening is persisted or sent to the partner.
- `AudioEngine` retains one context/mixer and its existing bounded short cues.
  One active object loop and at most one 40ms retiring loop are owned explicitly;
  repeated changes cancel the previous retiring source. Sources count toward
  the existing eight-voice ceiling. Reset/dispose stop both immediately.
- `AudioBuffers` retains its 2MiB decoded LRU and two pending decoder slots.
  Only allowlisted music clips get an eight-second/300KB file allowance; short
  cues retain the two-second/100KB allowance. Mono, finite, audible PCM and
  post-resampling peak normalization remain required. A failed/unsupported load
  leaves explicit unavailable/retry controls and never queues playback.
- Phaser's unused sound manager is disabled with `audio.noAudio`; the native
  browser check exposed its prior redundant context. All sound stays in the
  existing app engine. No streaming library or second context is introduced.

## Verification and limitations

**Eight distinct browser journeys pass across selected runs:** four Chromium
and four WebKit. Seven successful journeys were preserved before the final
one-case WebKit pass. No passing journey was deliberately rerun. Chromium verifies
native listening and all six decoded clips; WebKit records two explicit native-
audio-unavailable annotations and verifies shared controls/visuals instead.
The gallery contains 16 capture pairs / 32 original PNGs, with sizes and hashes.

TypeScript, changed-file ESLint/Prettier, Ruff/format, catalogue/guide sync,
35 existing short-cue recipe checks and runtime asset regeneration checks pass.
The final dotenv-free production/PWA build passes: **107 precache entries /
4102.67KiB** (Phase 3: 100 / 3262.45KiB). Six new WAVs total **845,064 bytes**;
existing short cues and their separate 600KB budget stay unchanged. Existing
build chunk/config-loader warnings remain; no build-system changes.

All owned fixture accounts, rows/uploads, API/app processes, disposable stacks
and the Docker Desktop started for verification are stopped. No persistent
preview remains. See the adjacent verification JSON for the aggregate receipt. The
targeted tests cover shared choices while OFF/ON, reload and purchasing all three
objects at the approved prices; real partner updates; explicit local consent,
track replacement and Stop; touch piano feedback, resumed floor movement,
front/flip views, reduced motion, 320px controls, landscape and decoded PCM.

The first selected unit run passed 64 tests; eight listening tests needed the
existing jsdom project rather than Node. Those eight and three newly added
rendering tests passed separately, followed by two additional focused lifecycle
tests. Seven further affected catalogue/sheet/audio-asset checks pass, including
one new clip-provenance/PCM regression. This totals **84 distinct targeted frontend tests**, not a full suite.
The 15 affected browser-control backend tests also pass. No SQL migration changed;
Phase 2 security/upgrade receipts are retained rather than repeated.

The first native run found Phaser's extra context and a test floor target outside
the 12-row room. Test-only speaker suppression also assumed an audio constructor;
Windows WebKit exposes neither standard nor prefixed realtime/offline Web Audio.
Its real unavailable-sound UI is now checked without claiming native playback
or PCM decoding. The app sound-manager fix and test fixtures were corrected. The
run was stopped through its owned Playwright process so the coordinator cleaned
its fixtures/services. Two successful Chromium journeys were preserved; the
remaining list was checked before launching only the six unfinished journeys.
Later remaining-only runs retained successful cases and corrected optional arrival
notifications in this targeted fixture, null-safe scene-remount polling and
inactive-page arrangement before capability changes. This avoids aborted WebKit
metadata reads during reload without suppressing browser errors. The test-only
preference initializer also now ignores about:blank, where WebKit denies storage. Failed/interrupted
runs remain in ignored logs. This is not claimed
as an uninterrupted green run or eight tests rerun together.

Chromium audio checks keep the real context/decoder/source graph and silence its
output destination. Its PCM checks use offline contexts, with no speaker output.
Windows WebKit verifies visual/shared controls and graceful sound unavailability;
its annotations explicitly record that native playback/PCM could not run. Automated
PCM checks do not replace listening to the sounds in the local review gallery.
Screenshots pair original page images with actual renderer buffers because
Windows WebKit page captures can omit WebGL. Front-view captures use Luke;
flipped captures include Ari from the Bumblebee family beside the partner.
These cover two representative looks, not all eight runtime combinations.

Physical iPhone/PWA acceptance, longer texture/source/listener measurements,
simultaneous move/store/selection races and broader old/new offline/upgrade
journeys remain Phase 5/6. Phase 3's actual production v5 cold-offline evidence
is preserved; this phase's new media browser journeys use the development app.
No full pre-PR gate, hosted migration, personal dotenv, paid tool or CI change.

## Review checkpoint

- [x] Approved original furniture, channels/music/notes integrated.
- [x] Saved power/media remain separate from local explicit listening.
- [x] Targeted unit/component/renderer checks completed.
- [x] Final native evidence/gallery and cleanup recorded.
- [x] User approved Review C and authorised Phase 5.

After approval, **Phase 5** focuses on interruption/race scenarios, older and
modern offline copies, repeated cleanup/resource measurements and phone polish.
Phase 6 then handles the remaining full local gate, release/recovery handoff and
one PR when authorised.

Regenerate assets from the repo root with the existing art interpreter:

```powershell
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build-object-assets.py --check
```

From `frontend`, package retained screenshots without services using
`node --import tsx scripts/build-object-gallery.ts --phase=4`. Future native
verification needs approval for its temporary services; do not repeat completed
journeys without changed inputs or a specific unresolved concern.

API references checked during implementation:
[Phaser 3.90 Image](https://docs.phaser.io/api-documentation/3.90.0/class/gameobjects-image),
[Phaser 3.90 Texture](https://docs.phaser.io/api-documentation/3.90.0/class/textures-texture),
[Web Audio sources](https://developer.mozilla.org/en-US/docs/Web/API/AudioBufferSourceNode),
[gesture resume](https://developer.mozilla.org/en-US/docs/Web/API/AudioContext/resume).
