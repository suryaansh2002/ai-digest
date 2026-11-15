# Issue #22, Phase 5: interruptions, saved copies and cleanup

Phase 4 is approved, committed and pushed as **`f46ed4d`**. The user approved Phase 5 and requested committing/pushing it and beginning
Phase 6 on `feature/22-shared-object-interactions`, keeping resource/token use low. This checkpoint adds interruption fixes and acceptance evidence, without
new furniture, prices, artwork, media files, dependencies or database migrations.

[Review gallery](issue-22/phase-5/index.html) ·
[Verification summary](issue-22/phase-5/validation.json) ·
[Overall phase tracker](ISSUE_22_INTERACTIVE_OBJECTS_PLAN.md)

## What changed

Three concrete lifecycle issues are addressed:

1. **Closing Interact stopped music.** A generic menu dismissal used the same
   audio reset as leaving the room. Menu dismissal now invalidates short feedback
   and its delayed callbacks, while preserving explicit local listening. Full
   room/account/background/mute resets still stop sources and revoke consent.
   Escape and the visible Close button use the same rule.
2. **Preparing could get stuck.** Saving the default track as its identical named
   selection advances the server revision without changing the sound. A cold
   preparation now checks the current logical track, so it offers the next
   explicit Listen tap instead of remaining on Preparing. It never autoplays.
3. **An uncertain save could finish a pending track change.** Listening now stops
   when that object's state becomes unconfirmed, and a late decode cannot start
   it. Refresh/reconciliation does not restore listening consent.

```mermaid
flowchart TD
  Close[Close or Escape from menu] --> Feedback[Cancel old short feedback]
  Close --> Music[Keep explicitly started music]
  Exit[Leave room / sign out / hide / mute] --> All[Cancel feedback and music]
  Late[Late response or decode] --> Check[Check account, view, consent and saved track]
  Check --> Reject[Discard obsolete work]
```

`AudioEngine` has separate feedback and object-listening generations. Full reset
advances both. A menu reset advances only feedback; it does not discard the
active player or an intentional confirmed-track replacement. Object preparation,
unlock and playback use the listening generation; existing short effects keep
their feedback scope. The context, mixer, source and cache bounds remain shared.

Development-only diagnostics expose counts for audio and typed-bus subscriptions
through the existing `__pocket` handle. They contain no audio/user data and the
production handle remains absent. Browser evidence measures canvas, texture/frame,
scene-child, subscription, source and cache counts rather than inferring cleanup
from screenshots. Shared browser helpers keep native speaker suppression and
inactive-page fixture arrangement in one place.

## Checks and review coverage

- **90 distinct targeted frontend tests pass across selected runs:** 20 new
  lifecycle/buffer/media-snapshot tests and 70 affected existing audio/controller/
  dialog/navigation tests. The initial listening checks reproduced two defects;
  only those failures were repeated before the later affected audio regression
  set. Duplicate passes are not counted twice. The menu regression also failed
  before the feedback/listening scope fix and then passed.
- **15 backend fixture tests pass.** The owned review fixture now assigns the
  approved purchase prices to its seeded media objects so store/sell checks use
  a legitimate paid-item value. No live wallet, catalogue price or economy rule
  changes. Existing Phase 2 SQL/security/upgrade receipts are preserved.
- Native journeys exercise competing partner writes, delayed state replies
  versus newer placement, transfer/storage/sale cleanup, delayed decoding across
  rooms, sign-out before a saved response arrives and repeated room/audio use.
- Production journeys check actual v5 media selections read only offline,
  unknown power/selection in an unchanged legacy v4 copy, no offline mutation or
  playback, and recovery without autoplay.
- The previously outstanding rotation, styled-room, general offline/PWA and
  actual legacy-v1-client upgrade journeys are included. Historical v1 assertions
  stay v1; modern test names/expectations say v5.
- All eight current looks are captured beside the active media objects, covering
  both character families. Reduced motion/front/flip proofs from earlier phases
  remain intact. These are existing poses/art, not new character animations.

**All 26 distinct browser journeys pass across selected runs:** 13 per engine,
including ten new media-lifecycle journeys and 16 outstanding offline/upgrade
journeys. The initial run passed 22; 21 unaffected passes were retained and five
remaining/affected cases passed in the selected follow-up. This is not an
uninterrupted green run, and no full pre-PR gate is claimed.

| Measurement after eight looks and repeated room/media use | Chromium | Windows WebKit |
|---|---:|---:|
| Attached canvas | 1 | 1 |
| Scene objects, before ? after | 230 ? 230 | 230 ? 230 |
| Textures, before ? after | 36 ? 36 | 36 ? 36 |
| Registered frames, before ? after | 1765 ? 1765 | 1765 ? 1765 |
| Typed-bus subscriptions | 13, each with one listener | 13, each with one listener |
| Final voices / loops / retiring loops / pending decodes | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Final decoded cache | 1,778,888 bytes; below 2MiB | 0; native audio unavailable |
| Native audio contexts created | 1 | 0; native audio unavailable |

The decoded cache warms intentionally rather than remaining empty; its bound,
not a zero-growth assertion, is tested. See the unmodified
[Chromium resource record](issue-22/phase-5/chromium/resources.json) and
[WebKit resource record](issue-22/phase-5/webkit/resources.json).
The gallery contains **28 capture pairs / 56 original PNGs**, including all eight
looks in both engines, confirmed-race cleanup, interrupted listening, modern
saved media and unknown legacy state. Hashes and dimensions are retained.
TypeScript, changed-file ESLint/Prettier, Ruff/format, catalogue/guide checks and
the final dotenv-free production/PWA build pass: **107 entries / 4103.02KiB**.
No new runtime asset files; existing chunk/config-loader warnings remain.
Production output was checked to contain neither `__pocket` nor `__roomScene`.
Exact resource measurements and the aggregate receipt are linked below. Successful journeys are retained between remaining-only
runs. A repeated Chromium decode journey is justified by the menu/audio scope
fix and its added assertion that playback survives dismissal; it is not an
unnecessary rerun. Failed resource/offline test assertions were corrected to
select the Saved status and unknown-state paragraphs precisely, excluding a
switch toast and select placeholder options. Browser errors are not filtered.

The installation's Windows WebKit has no native realtime/offline Web Audio. Its
journeys verify real unavailable-sound controls, shared state and navigation;
Chromium verifies actual native playback/cancellation. Existing Phase 4 PCM
results and original asset hashes are preserved. No speaker output is produced.
Physical iPhone/PWA listening, visual acceptance and device performance remain
human checks; desktop counts do not prove iPhone FPS or memory consumption.

## Resource and delivery boundary

The user approved one disposable Supabase/Realtime stack at a time, up to six
containers, owned test API/app servers and sequential browser engines. Unit
workers are capped at two. The gallery pairs original page screenshots with
actual renderer captures for Windows WebKit's known WebGL screenshot limitation.

No hosted data/migration, personal dotenv, paid service, workflow or CI change.
All owned fixture accounts, rows/uploads, API/app processes, disposable containers
and the Docker Desktop started for verification are stopped. No persistent app
preview remains. Build/precache counts and cleanup are in the verification record.

## Checkpoint

- [x] Interruption defects have deterministic regressions and fixes.
- [x] Selected frontend/backend checks complete; earlier unaffected results retained.
- [x] Native/production remaining cases and resource evidence finalized.
- [x] Owned temporary resources stopped; gallery inspected.
- [x] User approved Phase 5 and authorised Phase 6.

Next is **Phase 6**: current-main integration review, remaining full local pre-PR
gate, deployment/recovery handoff and one PR when authorised. It is not started
by this checkpoint. Migration 0027 still needs a separately reviewed hosted
deployment before the new object controls can be enabled there.
