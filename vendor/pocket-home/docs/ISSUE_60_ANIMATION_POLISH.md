# Pet interaction animation polish

Approved on 2026-11-05, on `bugfix/60-pet-play-movement` after bugfix `471153f`.
Parent: [#60](https://github.com/suryaansh2002/pocket-home/issues/60).

The larger additions are separately tracked in
[#61](https://github.com/suryaansh2002/pocket-home/issues/61): carrying/returning
the ball, species-specific artwork and genuine character pat/throw poses.
No implementation of those larger behaviours is included here.

## Delivered scope

| Interaction | Feedback | Ownership and cleanup |
| --- | --- | --- |
| Ready to throw | One ball appears beside the local avatar with a brief lift | Exists only while a valid throw is armed in the current view. Cancel, Edit, Details, pet removal, room change and destruction remove it. |
| Landing | The existing flight ends with one small bounce and a changing shadow | A pure motion function defines flight, bounce and rest. A catch cannot consume the ball before landing finishes. |
| Catch | A happy reaction and distinct original pixel sparkle | One sparkle per pet, expiring after 600ms; removed on pat, room hiding, pet removal or destruction. Uses the existing local retrieve sound owner. |
| Pat | Pet faces the person with a gentle nod/hop, then resumes its route | Uses existing directional idle artwork and the existing reaction timer. The optional broadcast origin supplies the person's position; no new wire field is required. |
| Feeding | Food icon floats beside the details portrait, portrait reacts, fullness fill transitions | Only after confirmed success. A keyed details component owns a single feedback timeout; closing/switching the pet prevents late responses from animating a different sheet. |
| Controls | Pet bar appears gently and Play/Cancel have pressed feedback | Only appearance/press effects. Input cancellation and removal remain immediate, without an exit animation delaying movement. |

```mermaid
flowchart LR
    A[Ready cue] --> B[Throw arc]
    B --> C[One landing bounce]
    C --> D[Chase]
    D --> E[Catch sparkle]
    E --> F[Resume activity]
```

The ready cue is local UI feedback. Actual throws, pat reactions and catches
remain shared using existing pet events/simulation. Feeding feedback in this
change belongs to the details sheet; it is not a new world eating animation.
No animation locks the character's controls or creates a database write per
frame. No database migration, economy change, new dependency or downloaded art
is needed.

## Reduced motion

- The ball appears directly at the target; no flight or landing bounce.
- The ready ball, facing pose, heart and catch sparkle remain static while shown.
- CSS appearance, press, portrait, food and fullness transitions are disabled by
  the existing system/device override rules. Status and fullness values still
  update immediately, and the feedback timeout still expires.
- Existing sound settings remain authoritative; remote effects do not acquire a
  new sound owner.

## Checkpoints

- [x] Create separate issue #61 and retain the current branch for small polish.
- [x] Implement all six effects using existing artwork and bounded resources.
- [x] Add tests for flight/bounce/rest, reduced motion, ready cue bounds and
  cleanup, facing expiry, sparkle lifecycle, confirmed/failed/late feeding and
  feedback timeout disposal.
- [x] Complete frontend static/unit/build checks and native-touch verification
  in Chromium and WebKit, sequentially.
- [x] Inspect screenshots and stop all owned services after verification.
- [x] Commit the implementation and record results here.

The user approved temporary disposable Supabase/API/app services and sequential
browser verification for this task. The interactive preview remains off.
Physical iPhone/PWA acceptance and the original persistent freeze are still
unperformed/unconfirmed; this cosmetic polish does not resolve that evidence gap.
An eventual PR still requires the full local pre-PR gate on its exact commit.

## Verification

The targeted unit/component run has **50 passing tests**. The full frontend
suite has **886 passing tests across 92 files**, capped at two workers. Lint,
type checking, formatting for changed TypeScript files and the production/PWA
build pass. The existing build advisory about large chunks remains.

The browser run passed **all 30 checks: 15 Chromium and 15 WebKit**, one worker,
engines sequentially, without retries. These include the existing #60 movement,
room switching and hidden pet-host checks; the ready cue and its cancellation;
the observed landing bounce and catch sparkle; successful feeding in full and
reduced motion; actual computed browser animation/transition styles; and normal
walking after the effects. Component tests cover pending, rejected and late
feeding responses, feedback expiry and timeout disposal. The catch cleanup test
now distinguishes the ball/shadow lifetime from the short-lived sparkle and
checks that the sparkle also expires.

Feeding screenshots were visually inspected in WebKit full motion and Chromium
reduced motion. The feedback is beside the portrait without obscuring controls.
Reduced-motion ball screenshots were also captured. Disposable accounts, rows
and uploads were cleaned, and no owned containers, API/app servers or browser
runners remained. Docker Desktop was started for this verification and stopped
after confirming no other containers existed. Unrelated editor processes were
left alone; no live data, hosted configuration or interactive preview changed.

SQL/backend suites were not rerun because no backend or schema changed. This is
targeted local acceptance, not the full gate required for a later PR or a
physical iPhone result.

Local verification artifacts are kept under ignored `frontend/test-results/`
with the `issue-60-animation-` prefix:

- `all-unit.log`, `unit.log`, `lint.log`, `typecheck.log`, `build.log`.
- `browser.log`, `browser-report.json`: the complete 30-check passing run.
- `feeding-full-{chromium,webkit}.png` and
  `feeding-reduce-{chromium,webkit}.png`: screenshots.
- `pixel-ball-reduced-motion-{chromium,webkit}.png`: ball screenshots.

No hosted workflow is enabled. Implementation remains local until a separate
push/review request.
