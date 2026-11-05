# Issue #60: pet Play/throw and room movement

Issue: [#60](https://github.com/suryaansh2002/pocket-home/issues/60)

Branch: `bugfix/60-pet-play-movement`

Investigated: 2026-11-05 (Asia/Singapore)

Verified baseline: `main` at `cedf647139fc98c221e63cdc37cfd587292012d7`

## Status and scope

The user subsequently approved six small animation improvements on this same
branch. Scope, implementation and new results are tracked in
[animation polish](ISSUE_60_ANIMATION_POLISH.md). Larger pet/character animations
are deferred to [#61](https://github.com/suryaansh2002/pocket-home/issues/61).

The user authorized implementing the fixes and investigating related issues on
2026-11-05. Implementation, unit verification and targeted browser verification
are complete. This is not a hosted release. Keep this issue on
one branch and one eventual PR.

**Reproduced on the baseline, fixed locally:** a pending Play/throw survived
switching rooms and consumed the first movement tap in the new room, creating
an invisible ball.

**Still unconfirmed:** the persistent iPhone freeze from the original report.
Do not declare that freeze resolved based only on fixing the confirmed input leak.

## What the user saw

On iPhone, Play/throw made the pet move without an apparent ball animation.
Character/room movement then misbehaved. Navigating to Shop or Feed and returning
to Room restored normal behaviour. The report concerns the user's character;
impact on the partner's character has not been established.

## Reproduction that is confirmed

1. Tap a pet in the living room and choose **Play**.
2. Before selecting a throw destination, use **Rooms** to enter **Kitchen**.
3. The pet action bar and pending throw incorrectly remain active.
4. Tap unobstructed kitchen floor. The character stays still; an invisible ball
   is created for the living-room pet.
5. Tap that floor again. The character walks normally.

Both engines recorded the avatar at `(104, 120)` before and after the first
kitchen tap, then at `(24, 88)` after the second tap. The first tap produced a
ball with `visible: false` and no avatar route.

```mermaid
flowchart TD
    A[Tap pet, then Play] --> B[Waiting for a throw target]
    B --> C[Switch to Kitchen]
    C --> D[Throw mode incorrectly stays active]
    D --> E[Tap kitchen floor]
    E --> F[Invisible ball; character stays still]
    F --> G[Tap again]
    G --> H[Character walks]
```

## Why it happened on the baseline

| Code | Finding |
| --- | --- |
| [petUi.ts](../frontend/src/features/pets/petUi.ts) | Pet selection and `throwFor` live in a global UI store without room scope. |
| [RoomScene.ts](../frontend/src/game/scenes/RoomScene.ts), `setArea()` | Room switching clears the avatar route but does not cancel pet selection or the pending throw. |
| `RoomScene.onTap()` | A pending throw consumes a floor tap before normal walking. |
| [PetActions.tsx](../frontend/src/features/pets/PetActions.tsx) | Rendering has no current-area guard. The eight-second dismissal timer does not provide immediate room-change cleanup. |
| [PetsLayer.ts](../frontend/src/game/entities/PetsLayer.ts), `addBall()` | An existing pet can receive a ball while the layer is hidden. |
| [RoomView.tsx](../frontend/src/features/room/RoomView.tsx) | Leaving the Room tab cancels pet UI and destroys the scene. This is consistent with the reported workaround. |

Hidden pet simulation is also legitimate: living-room pets should keep working
when a player views another room. A fix must distinguish an invalid local throw
from valid partner events and ongoing simulation. Rejecting every hidden-layer
ball could break that continuity.

## Baseline ball presentation

The current ball is an **8px tennis emoji**, with `11 x 8` world-pixel text bounds
in the measured browsers. It appears directly at its destination and stays there
until caught or expired. There is no flight or bounce animation.

Screenshots show the glyph drawing in these test browsers. That does not prove
that it draws clearly on an actual iPhone; emoji appearance depends on the
platform. A consistent sprite or code-drawn ball would avoid that dependency.

## Initial investigation: verification and limits

The final diagnostic run used native touchscreen events, a mobile viewport,
disposable accounts/data, and Chromium followed by WebKit, with one worker.

| Journey | Chromium | WebKit |
| --- | --- | --- |
| Completed throw, then walk and switch rooms/walk | Passed | Passed |
| Pat, then walk | Passed | Passed |
| Pending throw, switch rooms, first floor tap | Defect reproduced | Defect reproduced |
| Second floor tap after the leaked throw | Walking restored | Walking restored |
| Shop to Room cleanup snapshot | Diagnostic readiness error | Pet UI and balls cleared |

Four control journeys passed. Two pending-throw journeys failed their intended
state and movement assertions, confirming the defect. Chromium then also hit a
diagnostic-only error while inspecting the newly mounted scene too early after
Shop to Room. Its reproduction evidence was captured before that error.
Future regressions must await the new scene's readiness before inspecting it.

Initial WebKit diagnostics used overly short movement deadlines. Longer
deadlines allowed the completed-throw and pat controls to pass; the initial
timing failures are not evidence of a product freeze. Frontend typecheck passed.

At that checkpoint, no physical iPhone, installed PWA, partner-movement
regression or sustained repeated-interaction test had been completed. The full
persistent freeze was not reproduced. Current automated results follow below;
physical device acceptance remains unperformed.

All owned test services and disposable data were cleaned. Docker Desktop was
started for verification and stopped after confirming no containers remained.
Unrelated editor processes were left running. No live data was touched.

## Implemented fix

- Local pet selection carries the current `viewEpoch`. Room changes clear it
  synchronously in the scene; both the action bar and floor-input handler reject
  stale or wrong-room interactions.
- Editing, opening Details and removing the selected pet also cancel pending
  throws. Starting a pet interaction stops an old tap-to-walk route; the pet
  details sheet blocks background movement input.
- Balls use an original cached 10x10 pixel texture and shadow, with a 350ms arc.
  Reduced motion places the ball directly at its destination. The optional
  broadcast origin keeps partner flight consistent; older messages without it
  still work. Received targets/origins are bounded to the room.
- Ball destinations must be walkable and reachable by the pet. A failed local
  throw gives a clear rejection; blocked destinations and failed chases clean up
  ball drawings. Valid hidden living-room simulation remains allowed.
- Floating hearts are bounded to one per pet, expire during layer updates, and
  are destroyed on room hiding, pet removal or scene teardown. Balls and shadows
  are likewise cleaned on replacement, catch, expiry and destruction.
- A pet's play reaction pauses its existing walk/fetch route, rather than being
  erased by the next movement update. The route is retained and resumes after
  the reaction, so an interrupted fetch is not abandoned.

### Additional defects found and fixed

| Related defect | Evidence and regression |
| --- | --- |
| Edit hides a pending throw, then restores its old input state on exit | Component regression failed on baseline; now cancels it. |
| Removing the selected pet leaves a pending throw ID active | Component regression failed on baseline; now clears selection and throw. |
| Floating hearts remain in another room after switching | Layer regression failed on baseline; hiding removes the transient drawing. |
| Repeated pats accumulate many simultaneous floating hearts | Layer regression failed on baseline; live heart count is bounded per pet. |
| Blocked/unreachable balls are accepted even though the pet cannot fetch them | Layer regression failed on baseline; targets are validated and failed chases cleaned up. |
| Patting a moving pet loses the play animation on its next movement frame | Existing WebKit journey exposed it; deterministic simulation regression failed before the fix. Play now pauses, then resumes, the saved route. |

### Current verification

Seven new regression tests failed against the original implementation before
the fix. A further simulation regression reproduced the walking/play conflict
before that fix. The targeted component/layer suite has **30 passing tests**;
the pet simulation suite has **21 passing tests**. The
full frontend suite has **878 passing tests across 91 files**, with at most two
workers. Lint, type checking and the production/PWA build pass. The build retains
its existing large-chunk advisory.

The first browser run had 24 passes and two WebKit failures: the genuine
walking/play conflict above, and a new test's reload showing the normal iPhone
install hint over Play. The reload helper now dismisses that hint through its
button, as the existing sign-in helper already does. The final full targeted
browser run passed **all 26 journeys: 13 Chromium and 13 WebKit**, one worker,
engines sequentially, without retries. This includes repeated native-touch
room-switch/throw/walk cycles, both partners moving, Edit/Details cancellation,
tab remount recovery, reduced motion, existing pat/throw/catch checks, room
purchases/presence and hidden pet-host continuity. The pixel ball is visibly
drawn in inspected screenshots from both engines.

Disposable fixture accounts, rows and uploads were cleaned. No owned test
containers, API/app servers or browser runners remained. Docker Desktop,
started for these checks, was stopped after verifying there were no other
containers. The interactive preview stayed off; unrelated editor processes were
left alone.

No backend/schema changes were made, so SQL and backend suites are outside this
targeted verification. The full
local pre-PR gate remains required before an eventual PR.

### Design rationale

Make the local interaction belong to the room in which it started. Cancel it
when that room changes, and validate the room again before consuming a movement
tap as a throw. Keep valid pet simulation and partner events separate from local
input eligibility.

```mermaid
flowchart TD
    A[Player switches rooms] --> B[Cancel local pet selection and throw]
    B --> C[New room is ready]
    C --> D[First floor tap walks normally]
    E[Valid living-room pet simulation] --> F[Continues independently]
```

The implementation replaces the emoji with a pixel ball and short flight,
respects reduced motion, and preserves existing sound settings. Transient hearts
are removed on room change; valid balls continue hidden with the pet simulation.
Scene destruction releases both. Pet roaming between rooms remains separate
issue #15.

## Checkpoints

Implementation is authorized. Device acceptance and PR handoff remain separate.

- [x] **Investigation:** record the report, confirmed reproduction and limits;
  create issue #60 and its branch from main.
- [x] **Input fix:** add a failing regression, cancel local pet UI on room change,
  and guard local throw eligibility. Verify the first new-room tap walks.
- [x] **Ball feedback:** add consistent rendering and bounded animation/cleanup;
  verify normal and reduced-motion behaviour.
- [x] **Regression verification:** cover completed/pending throws, patting,
  repeated interactions, tab recovery, partner sync and room transitions using
  real touch events. Await scene readiness and use bounded, realistic deadlines.
- [ ] **Device acceptance:** reproduce the original flow on a physical iPhone
  and installed PWA. Record whether any persistent freeze remains and investigate
  it separately if it does.
- [ ] **Review handoff:** update the tracker and relevant user documentation,
  run the full local pre-PR gate on the exact commit, and open one PR when
  authorized. Hosted GitHub Actions remains disabled under the standing rule.

Ask before starting new resource-heavy verification services. The interactive
preview is not running.

## Follow-up acceptance and artifacts

### Physical iPhone acceptance (unperformed)

Use an approved preview or a reviewed release; this task has not started an
interactive preview. Record the iOS version and whether the app is Safari or
an installed PWA.

1. Tap Play, throw to clear floor away from the pet, then walk to several spots.
   Confirm that the ball is visible, the pet fetches it, and walking still works.
2. Tap Play, switch to Kitchen before throwing, and tap its floor once. Confirm
   immediate walking with no pet action bar or invisible throw.
3. Repeat between living room and other rooms, including after Edit and after
   opening/closing Details. Leave and return via Shop/Feed as a control; it must
   not be required to restore walking.
4. With the partner connected, confirm the chase is shared and both characters
   can move independently. Repeat with the pet host viewing another room.
5. With reduced motion enabled, confirm the same ball appears without flying.
   With sound off, confirm that throws/catches stay silent.
6. Repeat in the installed PWA. If movement freezes again, capture the exact
   action order, affected character(s), orientation, and whether the pet/room
   animations continue; keep the broader freeze investigation open.

### Local artifacts

- `issue-60-unit-red.log` and `issue-60-pat-animation-red.log`: failures recorded
  before the corresponding fixes.
- `issue-60-all-unit-final.log`, `issue-60-lint-final.log`,
  `issue-60-typecheck-final.log`, `issue-60-build-final.log`: passing local checks.
- `issue-60-browser-final.log` and `issue-60-browser-final-report.json`: final
  26-journey passing run.
- `issue-60-pixel-ball-chromium-final.png` and
  `issue-60-pixel-ball-webkit-final.png`: visually inspected screenshots.
- `issue-60-browser-first-report.json` and `issue-60-browser-first-artifacts/`:
  preserved evidence from the run that exposed the animation and setup problems.

Historical investigation artifacts:

These files remain local under ignored `frontend/test-results/` and are not
required to understand the committed findings:

- `pet-movement-both-report.json` and `pet-movement-both-diagnostic.log`.
- `*-final.json`: avatar, UI, route and rendered-ball snapshots by engine.
- `ball-visible-after-throw-*-final.png`: screenshots.
- `browser/`: failure traces and screenshots from the final run.
- `pet-movement-diagnostic.spec.ts`: temporary reproduction source, removed from
  the active test directory after verification; not yet a maintained regression.

Maintained regressions now live in `frontend/tests/pet-interactions.test.tsx`,
`frontend/tests/pets-layer.test.ts`, `frontend/tests/pets.test.ts` and
`frontend/e2e/pet-touch-movement.spec.ts`. The earlier diagnostic files are kept
as historical local evidence, not as part of the maintained test suite.
