# Testing Pocket Home

The testing implementation plan and current status are in
[TESTING_PHASES.md](TESTING_PHASES.md). The product-phase numbers in the manual
checklist below refer to the original build phases, not the testing programme.

## Automated checks from a fresh checkout

Use the Node version in the root `.nvmrc` (22.22.2). With nvm, run `nvm install`
and `nvm use`; on Windows, use the matching version with your Node version manager.
Python 3.11+ is supported; CI uses 3.11. Run commands from the indicated folder.

In `frontend/`:

```sh
npm ci
npm run format:check
npm run lint
npm run typecheck
npm run catalog:check
npm test
npm run test:coverage
npm run build
```

`npm test` and `npm run test:coverage` are alternative runs of the same tests.
`npm run catalog:check` verifies generated catalogue SQL and guide tables without
writing. Run `npm run catalog:sync` after an intentional catalogue change.
`npm run test:watch` runs them interactively. They require no `.env.local`, running
server or Supabase account. Standalone `vitest.config.ts` disables dotenv loading
and supplies dummy settings. Unexpected `fetch` calls fail unless explicitly
mocked. Browser isolation is handled by its separate coordinator below; the
ordinary development server still uses your application configuration.

Windows Chromium test launches share a temporary Playwright 1.64.1 backport in
`frontend/scripts/chromium-test-options.ts` for upstream
[socket allocation failures](https://github.com/microsoft/playwright/pull/43605).
It disables `TcpPortRandomizationWin`, preserving the full default feature list
and every other launch argument. Other platforms and WebKit are unchanged.
The artwork suite compares real effective Chromium command lines sequentially
to detect copied-default drift. Remove the helper when upgrading to a stable
Playwright release that includes the upstream fix. No OS settings are changed.

Each full-app journey owns one browser process and its three isolated player
contexts, closing the process before deleting its disposable accounts. Journeys
cannot retain graphics state from earlier tests. Shared-player behavior and
in-journey lifecycle/remount stress still use the same browser throughout.

In `backend/`, create and activate a virtual environment:

```sh
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-test.txt
python -m ruff check .
python -m ruff format --check tests integration
python -m pytest -q --cov --cov-report=term-missing --cov-report=xml --cov-report=html
```

Pytest fixtures remove `POCKET_*` variables for each test, use a temporary working
directory instead of a personal `.env`, clear cached settings and create a fresh
FastAPI app/client. Real HTTPX and Requests transports are blocked. Tests mock
external HTTP boundaries and use the in-process ASGI client for server routes.

## Room artwork checks (issue #2)

From `frontend/`, `npm run test:art` runs eight synthetic exporter regressions.
It needs Python and the pinned Pillow version in `scripts/requirements-art.txt`,
but no source packs, database or server. Set `POCKET_ART_PYTHON` to a separate
art environment; setup and source fingerprints are in
[`frontend/art/README.md`](../frontend/art/README.md).

`npm run art:rooms -- --check` compares all three generated outputs without
writing, using the pinned raw files in ignored `art/raw/issue-2-research/`.
In PowerShell use `npm.cmd` so forwarded option separators are preserved.
Ordinary `npm test` covers the committed atlas/hash, crop bounds, shared sheet
lookup, icons, placed furniture, placement previews and attribution links.

After process approval, `npm run test:art:browser` starts one owned loopback
Vite server on port 4179 and runs Chromium/WebKit sequentially, one browser at
a time. It uses actual Phaser/React renderers with prepared definitions; no
Docker, Supabase, backend or personal dotenv files. Playwright closes its server
afterward and refuses an occupied port. Screenshots/traces are under
`frontend/test-results/art-browser/`. This proof does not replace purchase,
realtime, offline or physical-phone acceptance in issue #2 Phase 4.

Issue #2 Phase 4 adds furnished layout/frame/icon checks to the standalone proof.
Its full-app `e2e/room-art-offline.spec.ts` runs against the production test build:
new floor/wall/rug purchases, partner updates, a cached-atlas fingerprint, creator
notice, saved placement/flip, offline read-only controls and reconnect. It uses
the existing disposable browser coordinator (`npm run e2e`) and needs process
approval. Results, screenshots and manual phone checks are in
[Phase 4 acceptance](ISSUE_2_PHASE_4_ACCEPTANCE.md).

## Scratch database checks

Start Docker, then run `npm run test:db` from `frontend/`. The TypeScript runner
works on Windows, macOS and Linux without Bash. It creates a uniquely named,
disposable Postgres 16 container with no exposed host port, applies every SQL
migration in filename order and the catalog seed, then runs every `*_test.sql` in
`backend/supabase/tests/`. It prints errors and exits nonzero on the first failure.
Startup and individual commands have time limits. Its own container is removed
on normal completion and caught errors; a forcibly terminated process may need
manual cleanup of its `pocket-pgtest-*` container.

Each migration file runs with `psql --single-transaction` and `ON_ERROR_STOP=1`,
so a failure rolls back the whole migration. The SQL suites keep their own
BEGIN/ROLLBACK and are not nested inside that wrapper.

The SQL suites use simplified Auth/Storage stubs. They check Postgres functions
and policies, but do not exercise real Supabase Auth, Storage HTTP APIs, Realtime,
or deployed webhook/cron extensions. The separate Phase 3 suite below exercises
real Auth, PostgREST and Storage.
Database runner regressions use a fake Docker command and run as ordinary unit
tests, without Docker.

## Test structure and coding conventions

### House upgrade rehearsals (issue #1)

The ordinary integration fixture continues applying all discovered migrations.
The separate `upgrade_stack` fixture uses an exact prefix through `0010`, in its
own disposable project, so future area migrations can be tested against populated
old homes. No environment variable changes the default suite's migration set.

From `backend/`, run the focused rehearsal with:

```sh
python -m pytest -c pytest-integration.ini integration/test_house_upgrade_baseline.py -s --junitxml=test-results/house-upgrade-baseline.xml
```

The normal full integration command also discovers these tests. The rehearsal
exercises real legacy HTTP requests, field preservation, actual SQL replay and
injected DDL/wallet failures through the CLI and scratch-style psql flags.
Synthetic probe migrations exist only inside the owned temp project. The
frozen version-1 saved-copy specimen runs through ordinary IndexedDB unit tests.

See [the house plan](ISSUE_1_HOUSE_AREAS_PLAN.md) for results and
[Phase 1 contracts](ISSUE_1_PHASE_1_CONTRACTS.md) for fixtures, cap/purchase cases
and client-update release gates. These helpers do not implement area purchases.

### Furniture pose contract and upgrade rehearsals (issue #3)

Migration 0021 adds managed placement versions and an explicit
`set_item_placement_v2` RPC. Fresh-schema checks use that RPC or the guarded
seven-argument legacy RPC; direct authenticated pose PATCH requests now return
403. Frozen pre-0011 fixtures retain their historical direct-PATCH expectations.

`furniture_rotation_test.sql` checks constraints, grants, full-pose/version rules,
pause behaviour and version exhaustion. Real Auth/PostgREST cases live in
`integration/test_furniture_rotation.py`: they force partner-write overlap and
catalogue-policy lock contention rather than relying on request timing. Nonzero
angles use private synthetic catalogue entries, not unregistered production art.

With approval for temporary database services, run these commands from `backend/`
**sequentially**. Each invocation exits and stops its owned stack before the next
starts, keeping at most one five-container stack alive:

```sh
python -m pytest -c pytest-integration.ini integration --ignore=integration/test_house_upgrade_baseline.py --ignore=integration/test_house_areas_upgrade.py --ignore=integration/test_furniture_rotation_upgrade.py -q -s --junitxml=test-results/issue3-phase2-fresh.xml
python -m pytest -c pytest-integration.ini integration/test_furniture_rotation_upgrade.py -q -s --junitxml=test-results/issue3-phase2-upgrade.xml
python -m pytest -c pytest-integration.ini integration/test_house_upgrade_baseline.py integration/test_house_areas_upgrade.py -q -s --junitxml=test-results/issue3-phase2-old-upgrades.xml
```

The new upgrade rehearsal starts through actual migration 0020, decorates and
expands homes, injects an atomic migration failure, then applies/replays actual
0021. It verifies field/coin/room/receipt preservation, old grant restoration on
rollback and nonzero-angle preservation on replay/seed refresh. The generated
seed applies its rotation tail only when the new column exists, so the pinned
0010 and 0020 projects remain usable. A single unfiltered full-suite invocation
may retain the session fresh stack while module upgrade stacks run; use the
separate invocations above when the resource budget permits only one stack.

See [Phase 2 evidence](ISSUE_3_PHASE_2_DATABASE.md) for the implementation,
compatibility limits, results and cleanup. These checks do not exercise Realtime,
the future Rotate UI, installed PWAs or hosted deployment.

### Shared audio foundation (issue #3)

`audio-engine.test.ts`, `audio-buffers.test.ts`, `sound.dom.test.ts` and the
settings/lifecycle cases check real policies against mocked browser APIs.
`game-audio-assets.test.ts` reproduces all adopted original WAVs, validates PCM
and hashes, and rejects unregistered downloads. `npm run audio:check` additionally
verifies the generated manifest; it starts no browser/server and runs in CI.

With the user's temporary-process approval, run from `frontend/`, sequentially:

```sh
npm run test:audio:browser -- --project=chromium
npm run test:audio:browser -- --project=webkit
```

Each command owns one loopback Vite server at port 4181 and one browser. It refuses
to reuse an existing server and stops owned resources on completion. The fixture
uses `vite.audio.config.ts` (`envDir: false`); no Supabase, Docker, FastAPI,
application login or personal dotenv file is needed. Real-time AudioContext
constructors are disabled before imports; OfflineAudioContext renders the actual
decoded assets and engine graph without speaker output. JSON attachments are
included in `test-results/audio-report.json`; copy that ignored report before
the next invocation if preserving both browser runs locally.

Native checks cover 44.1/48 kHz decoding, buffer/synth output, overlap/volume and
ended-node cleanup, corrupt-file fallback and stored settings with unavailable
real-time audio. The offline context's state/resume are shimmed; gesture and
interruption regressions use controlled unit APIs. Actual iPhone/PWA listening,
silent-switch behaviour, long-session fatigue and call/background recovery need
separate device checks. See [Phase 3 evidence](ISSUE_3_PHASE_3_AUDIO.md) for actual
run status. An actual missing offline renderer permits PCM skips only in Windows
WebKit; Chromium and non-Windows CI must supply it. The capability probe runs
before real-time output is disabled and records missing standard/legacy APIs.
Skipped PCM checks never count as native audio passes.

### Native furniture geometry and local walking (issue #3 Phase 4)

`rotated-placement.test.ts` checks actual approved non-square sofas at room
edges, beside rotated blockers/avatars and across a sealing path. Renderer
regressions check same-item/same-key frame changes, selection/depth and flip.
`footsteps.test.ts` checks distance cadence, resets and correction/no-backlog
rules. The exporter tests cover separate facing output names and original atlas
preservation. Use the pinned art environment in `frontend/art/README.md` for
`npm run test:art` and real-source `art:facings -- --check` reproduction.

The existing art-browser command now includes `rotations.html` and
`movement.html`, in addition to the old/new and furnished-room galleries:

```sh
npm run test:art:browser -- --project=chromium
npm run test:art:browser -- --project=webkit
```

Run these sequentially only with process approval. One owned loopback Vite server
and browser run at a time; no app preview, Supabase or backend service is needed.
The actual RoomScene uses dummy SDK configuration and no session startup. Request
guards reject external/backend origins while allowing Phaser's same-origin image
blobs. Real-time audio is disabled. Walking checks prove local cue requests during
actual motion (including offline), quiet conditions, blocked routes, position
corrections, hidden-drag refreshes and idempotent disposal. They do not prove
speaker output or two-client persistence; those retain their own checkpoints.

See [Phase 4 results](ISSUE_3_PHASE_4_SCENE.md) for exact runs, screenshots and
cleanup. Generated server angles still require a separately authorized seed
application; they do not activate house rotation.

### Saved furniture and interaction owners (issue #3 Phase 5)

`furniture-saves.test.ts`, `furniture-controls.test.tsx` and
`furniture-snapshots.test.ts` cover compare-and-set writes, stale drafts/gestures,
per-item serialization, delayed responses, paused rollout, uncertainty/timeout
reconciliation, strict modern reads and v1/v2-to-v3 offline boundaries.
`interaction-owners.test.tsx` and game component regressions verify correct local
outcomes/rewards, quiet remote/wallet updates, rejected inputs, scoped callbacks
and pet-family clips. Session/Realtime tests cover offline cached auth and queued
metadata reads; delayed room responses retain the sticky furniture contract.

With temporary process approval, run one engine at a time:

```sh
npm run e2e -- --project=chromium furniture-rotation room-art.spec.ts room-art-offline.spec.ts upgrade.spec.ts
npm run e2e -- --project=webkit furniture-rotation room-art.spec.ts room-art-offline.spec.ts upgrade.spec.ts
```

Each command owns one disposable Realtime-enabled Supabase stack, its test API,
app servers and one browser job, then cleans up. The fixture's named `furniture`
capability only enables/pauses its owned disposable house. No hosted rollout is
performed. The rotation journey covers two clients, draft placement, stale
writes, store/re-place, paused editing and reload. The production journey checks
the exact debounced pose in the current v4 copy, cached facing/audio assets and no offline writes.

The pinned-client upgrade keeps the actual old bundle unchanged. Migration 0021
now rejects its direct PATCH with 403/42501 even before expansion. The test
asserts that boundary, current-client edits and the actual old v1 PWA's offline
upgrade to the current v4 format. [Phase 5 evidence](ISSUE_3_PHASE_5_CONTROLS.md) records the historical v3 results,
visual proof and cleanup; full acceptance and physical listening remain Phase 6.

Issue #7 adds `area-style-snapshots.test.ts` for v4 styles/revisions, v1/v2/v3
read compatibility, modern fields received by old writers, malformed modern
metadata and draft exclusion. The frozen v1 specimen and v3 fixture remain
independent compatibility inputs. `room-style-offline.spec.ts` exercises the
production PWA with distinct saved room styles and a private preview, offline
navigation/write guards and catch-up on reconnect. `room-style-lifecycle.spec.ts`
checks missed updates without auto-follow, departed/returning presence and
repeated navigation/preview/remount resource bounds against actual Phaser state.
Run these browser checks only with service approval, one engine/stack at a time.
See [Phase 4 evidence](ISSUE_7_PHASE_4_OFFLINE_LIFECYCLE.md); the local frame samples
do not establish physical iPhone performance.

### General conventions

- Name tests after behavior/features, such as `settings.dom.test.ts`, rather than
  product phase numbers. Use descriptive scenario names and arrange/act/assert.
- `*.test.ts` runs in Node. `*.dom.test.ts` and `*.test.tsx` run in jsdom. Test
  discovery includes both `tests/` and `src/`. Browser journeys live in `e2e/`.
- Pure logic tests stay independent of DOM APIs. Component tests use React Testing
  Library and user-event in jsdom; the TSX environment checks also verify discovery.
- Use typed fixture factories in `tests/fixtures/`. Each call creates fresh data;
  override only values relevant to a scenario. Python tests use pytest fixtures.
- Every test must pass independently, regardless of order. Frontend setup resets
  Zustand stores created through `create`, mocks, stubbed globals/environment and
  fake timers. DOM setup also clears storage, body content and motion attributes.
  Register test-created subscriptions/listeners with Vitest `onTestFinished`, and
  use yielding fixtures or context managers for Python resources. Do not start
  application-wide background services in a unit-test import.
- Control clocks and randomness when asserting time-dependent behavior. Use
  condition-based waits, not arbitrary sleeps, for asynchronous behavior. Mock
  external boundaries; exercise actual business logic and error paths.
- Assert observable outcomes and permissions. Avoid broad snapshots, duplicated
  implementations and assertions that merely check values are truthy.
- Tests and test helpers are subject to lint/type checks, including Playwright
  files. Prettier checks frontend tests and new test infrastructure; Ruff checks
  backend code and formats tests. Generated coverage/build caches are ignored.

## Coverage and CI

Frontend reports are in `frontend/coverage/`: `index.html`, `lcov.info`, and
`coverage-summary.json`. Backend HTML is in `backend/coverage/html/`; machine-readable
coverage is in `backend/coverage/coverage.xml`. Both reports include untested source
files. Phase 1 establishes a baseline without a percentage gate. Later phases
should add justified coverage requirements for critical logic and failure paths.

**There is no hosted CI.** GitHub Actions is switched off for this repo: it is private, so it has a monthly
minutes allowance and going over it costs money (the allowance ran out on 3 November 2026). Tests run on your own
machine instead, and **all of them must pass locally before a PR is opened**:

```
scripts/pre-pr.sh          # lint, format, types, catalogue, unit + component tests with coverage, production build,
                           # backend ruff + pytest, SQL suites, Supabase integration, and the Chromium and WebKit
                           # browser journeys (needs Docker running; stops at the first failure)
scripts/pre-pr.sh --fast   # the same without the Docker suites: a quick check while working, not enough for a PR
scripts/pre-pr.sh --resume # after a failure on the SAME commit: reuse the stages that already passed, rerun from the failing one
scripts/pre-pr.sh --no-skip # force the whole gate even for a docs-only change
scripts/pre-pr.sh --base REF # compare against REF instead of origin/main when deciding if a change is docs-only
scripts/pre-pr.sh --no-reuse # do not reuse backend/database stages that passed on identical inputs in an earlier receipt
scripts/pre-pr.sh --no-classify # do not re-run failing browser journeys in isolation to classify them
```

A full gate takes about 21 minutes, 15 to 16 of them the two browser engines. Two things keep that from being paid
more than needed (issue #101), neither of which weakens what a code change is checked against:

- **Docs-only changes skip the code stages.** If every file changed since the merge base with `origin/main` is a
  Markdown file that no build or test reads (a root `*.md` or any `docs/**/*.md`, **except `docs/GUIDE.md`**, which is
  bundled into the app and checked by the catalogue sync), only `format:check` and `catalog:check` run. The receipt
  records `"mode": "docs-only"`, the changed files and what was skipped, so it cannot be mistaken for a full gate. Any
  other file in the change, an empty change, or an unknown `origin/main` (run `git fetch` first) runs the full gate.
- **`--resume` reuses passed stages, only on the exact same commit.** A run stops at its first failure, so the stages
  before it passed. `--resume` takes the newest receipt for this exact commit, reuses that leading run of passed stages
  (only if the commit, the stage list and the stage order still match) and runs from the first stage that did not.
  The final receipt lists all stages, marks reused ones `"reused": true` with the receipt they came from, and the
  usual check that the head and tree did not change during the run still applies. It is for a flaky or fixed-test rerun
  of a later stage; change any committed file and it starts over, because the commit differs.

Four more things keep a good change from paying for a bad run (issue #127):

- **Every cheap static stage runs together.** `format:check`, `lint`, `typecheck`, `catalog:check`, `audio:check`,
  `objects:check`, browser discovery, backend lint and format and art lint and format all run even if one fails, and the
  gate then stops *before* the long stages, so one run lists every static error instead of one per run. The expensive
  stages (coverage, build, the database and the browsers) still stop at their first failure.
- **A failing stage names its failing tests.** The terminal summary and `report.json` (`failed_tests` on the stage) list
  the Playwright journeys, pytest tests and vitest tests that failed, instead of only the tail of one log.
- **A sleeping machine is reported as such.** Each stage records its wall-clock and monotonic duration; if the wall
  clock ran more than a minute further than the monotonic one, the machine was suspended (`slept_seconds` on the stage).
  If a stage that failed also slept, the gate prints `INCONCLUSIVE`, records it in the receipt and exits **75**, not as
  a test failure: nothing passed, rerun with `--resume`. On macOS the gate asks `caffeinate` to keep the machine awake
  for its own lifetime; that cannot stop a laptop on battery with its lid closed from sleeping, so the detection stays.
- **Backend and database stages are reused across commits when their inputs are identical.** `backend coverage`, `SQL
  suites`, `fresh integration`, the four upgrade rehearsals and `object state upgrade and races` depend only on
  `backend/`, `frontend/scripts/`, `frontend/package.json` and `scripts/`. Each such stage records the git tree ids of
  those paths and its command; a later run reuses a stage when an earlier **passing, full** receipt has the same ids and
  command for it, and says `passed on <commit> with identical inputs, reused` (the receipt keeps `reused_from` pointing at
  the run that actually ran it). The browser stages and the frontend stages never reuse across commits (their inputs are
  the whole app), and `--no-reuse` turns it off. This is the usual saving of about seven minutes on a change that
  leaves `backend/` alone.

Five more things make a failure cheaper and easier to read (issue #127, second phase):

- **The most failure-prone journeys run first.** `frontend/e2e/canary.json` lists a few quick spec files that have
  failed most often. The gate runs them first in each engine (`chromium canary`, `webkit canary`: `npm run e2e --
  --project=<engine> --set=canary`, about three minutes), before the long database stages, and the later `journeys`
  stages run everything else (`--set=rest`), so every journey still runs exactly once. A bad change now fails in
  minutes instead of after the whole browser stage. The harness takes `--set` itself, because it strips every
  `POCKET_*` variable from the environment it hands to Playwright.
- **A failing browser stage is classified.** When a `canary` or `journeys` stage fails with up to eight failing
  journeys, the gate re-runs just those, three times each, in isolation (one extra disposable stack), and prints and
  records for each: `fails every time` (a real defect or a broken test), `intermittent: failed 1 of 3 reruns` (a
  race), or `could not reproduce`. More than eight failures in one stage is reported as pointing at the machine, not
  at the journeys. The classification never changes the result: the gate still fails and the exit code is unchanged.
  `--no-classify` skips it.
- **Disposable stacks start more reliably.** Ports are picked below the range operating systems give to outgoing
  connections and checked on every interface (as Docker publishes them), a port collision is retried up to five times
  with a growing pause, and after a stack stops the harness waits until its containers are really gone, so the next
  stack never races Docker for the same ports.
- **Journeys wait for state, not for time.** `frontend/e2e/settled.ts` has the shared waits (`canvasSettled`,
  `furnitureReady`, `presenceSynced`, `realtimeJoined`, `avatarStill`) and `tileScreen` uses `canvasSettled`.
  `tests/e2e-hygiene.test.ts` fails on any new `waitForTimeout` that is not on its short list of deliberate "nothing
  should happen" checks, each with its reason.
- **The pet simulation is seeded in browser runs.** The `home` fixture sets `window.__POCKET_SEED__` (option
  `petSeed`, default 1; `false` for real randomness), which only the development server honours, so a pet does not
  choose to nap or play at a different moment on every run.

Deliberately not done: running the two browser engines side by side (the journeys are timing-sensitive and the machine
is already at a load of 8 to 12 during one engine, so it would trade a faster run for more failures), and a fake clock
(the app's realtime and timers need real time; the seeded pets and the settled-state waits remove the races that
mattered).

`.github/workflows/ci.yml` is kept (switched off) as the record of what the old CI ran; the script mirrors it.
The PR description should say the script passed, with the date and the commit it ran on.
Browser HTML/JUnit/JSON reports, traces and failure screenshots are written locally. Retries are disabled so
intermittent failures remain visible.

## Phase 4: component regressions

The existing `npm test` and `npm run test:coverage` commands include component
tests; no separate server, browser or Supabase project is needed. To run a focused
file from `frontend/`, use `npm test -- quests-page`. Runtime versions remain the
ones declared above. Test dependencies pin React Testing Library, user-event and
jest-dom; DOM-specific matchers are loaded only in the jsdom project.
See the official [React Testing Library setup](https://testing-library.com/docs/react-testing-library/setup/)
and [user-event interaction guide](https://testing-library.com/docs/user-event/intro/)
for the APIs used in these tests.

Tests render actual feature components and Zustand stores. They interact through
roles, labels, typing, keyboard navigation and clicks, then assert visible state,
disabled controls, persisted request payloads and rollback. The hidden native
photo input is selected explicitly for `user.upload`. The suite covers:

- Authentication/pairing validation, pending submissions, server errors and retries.
- Photo preview/revocation, captions, posting/retry, daily limits and reward messages.
- Feed day grouping, both reveal-flag states, signed URLs, reactions and photo dialogs.
- Shop affordability, inventory, theme changes, pet readiness/feeding, and room editing.
- Offline/reconnect controls, profile/device preferences, clipboard failure and notifications.
- Application loading/session routing, navigation messages, crash fallback, toast lifetime
  and coin feedback.

The common component fixture fixes the date while leaving asynchronous scheduling
real. HTTP scenarios use the real Supabase client with controlled `fetch`
responses. Auth SDK calls and native notification operations are controlled at
their boundaries. Audio and toast requests are isolated in feature tests; a
separate suite tests the actual toast rendering and timers. Application-shell
tests replace Phaser, the realtime bridge and PWA registration, and control session
startup. They do not establish that those browser services work.

Explicit DOM teardown unmounts React before resetting stores and clears browser
state. Stack-ordered hooks preserve this lifecycle without enabling Vitest
globals. Deferred promises verify pending states and are settled before teardown.
The test Vite server permits `frontend/` and `docs/` so the real guide can load.

Phase 4 originally recorded seven expected failures for five defects. Those
defects are now fixed and the cases run as ordinary regressions, documented in
[TESTING_DEFECTS.md](TESTING_DEFECTS.md). Parser regressions retain a bounded child
process to contain any future loop; component guide tests use the actual source
without a line-ending mock.
No snapshots or CSS-class assertions are used. jsdom does not implement layout,
image decoding or full native form validation: password `minlength` is checked as
a declared constraint here; real enforcement belongs to Phase 5 browser tests.
The Reload recovery control is rendered here; actual page reload needs a browser.

## Phase 2 logic and service regressions

The data tests use the actual Supabase client with intercepted HTTP responses,
so query construction and response handling are exercised. Saved-copy tests use
`fake-indexeddb` with `idb-keyval` for persistence; the debounce test mocks storage
separately so fake clock scheduling does not interfere with IndexedDB tasks.
Backend service tests replace HTTPX's outbound transport while keeping route
authentication, request validation and service logic active.

Defects found by the testing programme are listed in
[TESTING_DEFECTS.md](TESTING_DEFECTS.md), with the desired behavior, exact test file
and status. While a defect is open its test runs as an expected failure (Vitest
`it.fails`, strict pytest `xfail`); an unexpected pass is an error, so remove the
marker when the defect is fixed. All sixteen tracked defects now have fixes:
frontend, backend and browser suites contain no expected-failure markers. The
full suite must pass normally, including every previously failing regression.

Unit tests contact no Supabase project or push delivery service. The integration
suite uses its own local Supabase project. Browser journeys use their own local
stack as described below; installed-iPhone behavior requires device checks.

## Phase 3: disposable Supabase integration

Install frontend dependencies first (`npm ci` in `frontend/`) and use the Node
runtime in `.nvmrc`. Start Docker Desktop (or Docker Engine on Linux). In an
activated Python environment, run from `backend/`:

```sh
python -m pip install -r requirements-integration.txt
python -m pytest -c pytest-integration.ini -s --junitxml=test-results/integration.xml
```

The integration config is explicit: ordinary `pytest` runs only `tests/`, without
Docker. Integration tests live in `backend/integration/`, separate from the unit
suite's outgoing-network guards. Tests use the pinned Supabase CLI development
dependency and psycopg for independent SQL transactions. No Supabase account,
hosted-project credentials or application `.env` files are needed.

Each run generates a `pocket-test-<12 hex digits>` project in the OS temporary
directory, chooses unused ports and applies copies of all actual migrations
and catalog seed. PostgreSQL 17, GoTrue, PostgREST, Kong and Storage run in Docker;
Auth and Storage are not stubbed. Test accounts sign in through GoTrue. Backend
notification tests use the local modern secret key; legacy service-role JWTs
are reserved for authenticated fixture administration. The key distinction is
documented in [Supabase's API key guide](https://supabase.com/docs/guides/getting-started/api-keys).

Before any SQL fixture writes, the harness validates loopback URLs and ports and
checks that Docker published the database port from this run's own container.
Setup uses privileged access only to arrange data that would otherwise take days
(egg readiness, prior streak dates, wallet limits). Assertions exercise user
tokens over real HTTP and inspect persisted results. Unit checks verify the
endpoint and cleanup guards independently of Docker.

The suite covers:

- Fresh migrations, seeds, Auth profile creation and RLS on every application table.
- Two-person pairing, populated outsider read boundaries, profile/subscription
  privacy, server-owned columns and denied direct inventory/membership inserts.
- Private photo uploads, room/user-folder checks, downloads, signed URL lifetime
  and tampering, outsider deletion and owner cleanup.
- Room-local daily dates, five-photo limits, first-post rewards, shared streaks,
  weekly bonuses and missed-day resets.
- Overlapping joins, purchases, posts, hatching and feeding. A separate SQL
  transaction holds the relevant lock until both HTTP requests are visibly
  blocked, then releases it. Bounded condition polling avoids timing guesses.
- Reminder service queries against the real database; actual push delivery is
  intercepted at `send_one`, so no external notification is sent.

Open defects are executed as strict xfails, linked in
[TESTING_DEFECTS.md](TESTING_DEFECTS.md); there are currently none in the integration
suite. An integration marker should accept only the specific reproduced symptom
through `KnownRegression`, so unrelated setup failures still fail CI. An unexpected
pass also fails CI until its marker is removed.

Cleanup deletes this run's fixture rows/accounts and stops only its generated
project with `--no-backup`, even when an assertion fails. Existing local projects
are left running. The first run downloads substantial Docker images; subsequent
runs reuse those images. A forcibly killed process can bypass cleanup: use the
printed project ID and, from `frontend/`, run
`npx --no-install supabase stop --project-id pocket-test-<printed-id> --no-backup`.
Never use `stop --all` or reset another local project.

These are fresh-install tests, not a production database upgrade rehearsal or
load test. The local PostgreSQL major is pinned to 17; compatibility with the
hosted project's actual version needs separate verification. Realtime, deployed
`push_hooks.sql`/pg_cron, physical push delivery, browser journeys and installed
PWA behavior are outside this suite. Phase 4 adds component regressions; Phase 5
adds isolated browser journeys.

## Automated (Playwright)

Use the pinned Node runtime and an activated Python 3.11+ environment. Install
`backend/requirements-integration.txt` in that environment, then from `frontend/`:

```sh
npm ci
npx --no-install playwright install chromium webkit
npm run e2e
# Focus one engine or journey:
npm run e2e -- --project=chromium room.spec.ts
```

On Linux, browser system libraries may also be needed; CI installs them with
`npx --no-install playwright install --with-deps <browser>`. `npm run e2e` runs the
coordinator with `python`, or `python3` if there is no `python` (macOS). To use a
specific interpreter, such as a virtual environment's, set `POCKET_TEST_PYTHON` to its
executable path; an explicit value is never replaced. Start Docker first. No account, `.env.local`, `.env.admin`,
Supabase management token or separately running app/API server is required.

The coordinator creates a uniquely named local Supabase project with real Auth,
PostgREST, Realtime and Storage. It applies actual migrations/catalog data and
validates database ownership before any fixture writes. It starts independent
Vite development/production-preview servers and the actual FastAPI extras app
on unused loopback ports. It never reuses existing servers or stops another
Supabase project. Direct `playwright test` execution lacks the required owned
environment and fails before account creation; use `npm run e2e`.

The frontend source, public assets and actual guide are copied into an OS-temp
workspace without personal dotenv files. Text files use the repository's LF
checkout policy, matching a fresh CI checkout. Installed dependencies are linked
without copying or changing them; cleanup removes only the link itself. The
test-only Vite [serving allow list](https://vite.dev/config/server-options.html#server-fs-allow)
includes that dependency directory so real linked font assets can load. Builds
disable dotenv loading and receive only generated local public settings. This
canonical source copy follows checkout conventions; the parser itself now also
handles CRLF and bare-CR sources. Bounded parser regressions execute separately.

Each test reserves unique `@example.test` credentials and signs up through the
actual UI in separate browser contexts. The fixture control API has one random
run token, is bound to loopback, and accepts registered scope IDs and a small
set of named arrangements (wallet, egg readiness, pet hunger). It accepts
no arbitrary SQL. A scoped update capability rebuilds only the owned production
artifact with a fresh version for the service-worker update journey.
Database/service-role keys stay in Python and never enter the
browser bundle. Unit tests exercise authorization, scope and mutation validation.
Browser guards reject hosted endpoints, unexpected outbound origins and uncaught
JavaScript errors.

Tests use accessible UI controls and read-only development hooks for canvas/state
observations. They cover pairing, presence, movement, inventory/theme sync, photo
compression/storage/rewards/privacy, reactions, pets/food, settings, native form
validation and real notification subscription APIs. WebSocket interruption is
controlled through Playwright's proxy while forwarding ordinary traffic to the
real Realtime server. Missed updates are asserted after reconnection. A separate viewport journey
checks portrait and landscape canvas sizes, recording native layout and Phaser
state; REG-016 verifies the settled-host resize fix and pointer mapping after
returning from landscape to portrait.

Production PWA journeys use the normal application URL, without development
handles or diagnostic probes. They wait for actual service-worker control and
IndexedDB snapshot contents, then test offline reload, disabled actions,
recovery and saved-data removal on sign-out. The iPhone install hint is dismissed
through its own button when shown. The update journey publishes a new build,
requests a native registration update, accepts the application's prompt and
checks the new version. Canvas interactions bring the relevant page to the
foreground so WebKit's background frame throttling does not affect assertions.
Assertions use observable conditions rather
than fixed sleeps. Playwright's [fixtures](https://playwright.dev/docs/test-fixtures),
[WebSocket routing](https://playwright.dev/docs/api/class-websocketroute) and
[service-worker guide](https://playwright.dev/docs/service-workers) describe these APIs.

After every test, contexts are closed and its accounts, rooms and uploaded files
are deleted from this run's project. A final cleanup handles any unfinished
scopes and checks for zero users/rooms/photo objects before stopping the owned
servers/project. Failing tests still clean up. A forcibly killed coordinator may
need its printed `pocket-test-*` project stopped manually, as described above;
never use `stop --all`.

Reports are in `frontend/playwright-report/` and `frontend/test-results/`; Vite
startup and production build logs are retained under `test-results/services/`.
Failures
retain trace ZIPs and per-actor screenshots. These contain synthetic test data
and temporary local tokens, not personal-project data. To inspect a trace, run
`npx --no-install playwright show-trace <trace.zip>`. Known browser regressions
are ordinary passing assertions listed in [TESTING_DEFECTS.md](TESTING_DEFECTS.md).
Previously expected failures have been removed after reproducing and fixing their
causes; setup and behavior failures both fail the run.

WebKit emulates an iPhone viewport; it is not a physical iPhone or installed iOS
Safari. Real camera/EXIF orientation, Home Screen installation, device rotation,
OS suspension/foreground recovery and actual push delivery still need manual
device verification. Record these using [TESTING_DEVICE_CHECKLIST.md](TESTING_DEVICE_CHECKLIST.md).
Deployed cron/webhook wiring and hosted upgrade rehearsals
also remain separate. Test runners never send physical push notifications.

## Issue #1: house-area acceptance

The current issue's phases are tracked separately in
[ISSUE_1_HOUSE_AREAS_PLAN.md](ISSUE_1_HOUSE_AREAS_PLAN.md). Run the complete suites
for policies/caps, atomic wallet spending, ownership, upgrade/replay, room UI,
scene isolation, presence/pets, pending receipts and offline restoration.

`e2e/upgrade.spec.ts` also builds the actual pre-area client from the fixed commit
`1ab17978bf76e6e0899cd1a099fdc90b9d5a02cc`. The browser CI checkout includes full
history for this purpose. A dependency-lock mismatch fails rather than silently
testing old code against different installed dependencies. The export includes
only tracked client/guide paths; dotenv, symlinks and escaping entries are refused.

An authenticated, scope-owned `publish-baseline` test capability serves that build
on the existing disposable production origin. It creates no additional app server
and cannot select another revision or path. Run browser jobs with one worker:
production-bundle changes belong to this run and must be sequential. The test
uses the baseline UI for pairing, furniture purchases/legacy placement and themes,
checks old-write rejection after expansion, and updates the real service worker.
Its actual version 1 cache remains read only through offline activation/reload,
then resolves to real area IDs and a complete version 2 cache after reconnecting.
No test substitutes a new mock bundle for the baseline.

These are disposable tests, not authorization to enable a hosted house. Follow
[the release checklist](ISSUE_1_RELEASE_CHECKLIST.md), including both partners'
installed-client updates and an area-aware recovery build. Keep all sixteen
tracked defect regressions as ordinary assertions. The manual sections below
retain their original product-phase numbering.

## Phase 2: live room (manual)

1. Sign in as person A in one browser and person B in another (a private window works). Both should be in the same room.
2. Both see their own avatar in the room within a second. When both are online, each sees the other's avatar and the green dot in the header.
3. Click or tap a floor tile: your avatar walks there along a path. Walls are not walkable.
4. Desktop: WASD or arrow keys move freely. Keyboard cancels a tap-to-walk in progress.
5. Move on one side: the other side shows smooth movement (no jumps) with the right facing direction.
6. Close one browser tab: the other loses that avatar and the dot goes grey.
7. Resize the window or rotate the phone: the room re-fits and stays crisp.
8. iPhone: background the app for 30 seconds, then reopen. The room should recover without a manual reload (you may briefly see "Reconnecting...").
9. Settings: change your character or name; the other person sees it update live.

## Phase 3: shop and decorating (manual extras)

1. Shop tab: Furniture, Decor, Walls, Floors, Food, Eggs. A card you can't afford is disabled and says why. Eggs say "Coming soon" until Phase 5.
2. Buy something: coins drop right away on both phones. Try buying with too few coins: it refuses.
3. Room, Edit room, Inventory: tap an item, tap or drag in the room (green = OK, pink = blocked), Place item.
4. Tap a placed item: Flip, Store, or drag to move. The other phone updates within about a second.
5. Try to wall yourself in or put furniture on your partner: it refuses with a reason.
6. Walk around the new furniture: avatars pass behind tall pieces and are blocked by solid ones.
7. Both people edit at once: last write wins; if your partner moves what you're dragging, your drag cancels.

## Phase 4: quests (manual extras)

1. The Quests tab says "Share a photo from your day" (no prompt). Take photo opens the camera (or library on iPhone).
2. Portrait and landscape iPhone photos both appear upright in the feed. This is the one thing automation can't check.
3. The photo is shrunk to 1600px and under about 500 KB; thumbnails are 400px.
4. Post: coins go up (+10; a second photo the same day earns nothing and your partner gets no second toast), a "+10" floats by the coin counter, and your partner gets a toast. When both have posted: +20 more and the streak becomes 1.
5. Change your phone or a test account's date to check the day rollover (it follows the room timezone, Asia/Singapore).
6. Reactions: one per person per post; tapping again removes it. On your own photo there are no reaction buttons, only your partner's counts.
7. A person outside the room (third account) sees nothing and gets no photo links (automated in `npm run e2e`).

## Phase 5: pets (manual extras)

1. Shop, Eggs: buy a Forest egg (50 coins). Pets tab, Nursery shows a 30-minute countdown on both phones. Hatch stays disabled until it's ready.
2. When ready, tap Hatch: a reveal shows the species and a rarity badge. Your partner gets a "new pet hatched" toast.
3. In the Room tab the pet wanders, pauses, and sometimes curls up (a 💤). The two phones should show it in about the same place. Walk around: pets hop away if you place furniture on them.
4. Tap the pet in the room: its sheet opens (rename, hunger bar, feed).
5. Buy food in the Shop (Food tab), then feed from the pet sheet. Hunger drops about 4% an hour (a 🍖 appears over a hungry pet). Pets never leave or die.
6. Leave the Room tab on one phone: the other phone keeps the pets moving (it takes over the simulation after 3 seconds).
7. Rarity is server-random (weights 70 / 25 / 5). To see rare ones quickly you'd need many eggs; the database test checks the odds.

## Phase 6: polish (manual extras)

1. Settings: pick Luke, Max, Chloe or Ella and a colour, Save profile. Your partner sees the change live (character, name, ring).
2. Sound is on by default. Buy something, place it, post a photo, hatch an egg: short beeps. Switch Sound effects off in Settings and it stays off. On iPhone, sounds start after your first tap.
3. Settings, Animations: "Reduce animations" stops the floating +coins and the hatch bounce.
4. Settings, "How Pocket Home works" opens the guide. Check a price in it against the Shop.
5. Airplane mode: open the app (installed from the home screen). It shows your last saved copy with an offline banner; buying, posting, feeding and editing are switched off. Turn airplane mode off and it recovers by itself.
6. Add `?debug=1` to the address for an FPS, connection and ping overlay. Look for a steady 60 FPS on the older iPhone while pets and both of you are moving.
7. Keyboard (desktop): Tab reaches every button and you can see the focus ring.
8. Automated: `npm run e2e` runs isolated Chromium/WebKit journeys, including offline cold starts against a production build.

## Phase 7: notifications (needs the deployed app and server)

1. On each iPhone, open the installed app: Settings → Notifications → Turn notifications on → Allow. (In a Safari tab it explains you must install first.)
2. One person posts the daily photo. The other should get "<name> posted today's photo" within a few seconds. Tap it: the app opens on the Feed.
3. With the app open and visible, repeat: no system notification, just the in-app toast.
4. Before posting today, wait for the daily reminder (or run the cron job's SQL by hand). Only the person who hasn't posted gets it. After both post, no reminder.
5. Turn notifications off in Settings, post again: nothing arrives. Turn them on again: it works.
6. Stop or sleep the server, then post: the post must still succeed and earn coins.
7. Automated: backend unit/integration tests cover identity, secret checks, reminders, subscription privacy and failure handling. `e2e/push.spec.ts` verifies the actual subscribe/unsubscribe routes against disposable local services started by `npm run e2e`. Actual delivery to a phone remains a device check.


### Issue #3 full local acceptance

The cross-platform entry is `scripts/pre-pr.sh`, or on Windows PowerShell
`backend\.venv\Scripts\python.exe scripts/pre_pr.py`. Both execute the same
full gate, including audio and separate fresh/upgrade projects. `--list` is
read-only and `--fast` never qualifies for a PR. A docs-only change runs only the cheap checks and a `--resume`
reuses same-commit passed stages (see the top of this section's gate notes above). No dependency upgrades are
performed during a run; install requirements beforehand. Receipts/logs identify
the exact clean commit under `frontend/test-results/pre-pr/`. See
[Phase 6 acceptance](ISSUE_3_PHASE_6_ACCEPTANCE.md) for actual result handoff and
the physical phone/listening checklist, which browser automation cannot complete.

## Issue #22 targeted media checks

The Phase 4 object tests cover native media frames, confirmed accessible choices,
local listening consent and bounded source/cache cleanup. The affected catalogue,
sheet and original-cue checks also account for the three new objects and six
explicitly registered object clips. `npm run audio:check` still verifies the 35
short-cue recipes; verify the six object WAVs and original media sheet separately
with the existing art interpreter:

```powershell
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build-object-assets.py --check
```

`frontend/e2e/object-media.spec.ts` uses owned disposable accounts and real shared
state, with speaker output muted only at the test destination. Windows WebKit
has no native realtime/offline Web Audio in this installation; those branches
verify actual unavailable controls and record annotations, not synthetic audio
passes. Chromium checks native listening and six decoded PCM files. The fixture
can disable unrelated arrival notifications before first load and arranges its
capabilities while app pages are inactive. No browser errors are filtered out.
See [actual results, previews and limits](ISSUE_22_PHASE_4_MEDIA.md). Ask before
services; preserve successful cases and validate a remaining-test list with
`playwright test --list --test-list <path>` before starting another stack.

## Issue #22 interruption and cleanup checks

Phase 5 adds deterministic tests for cancelled/out-of-order decodes, uncertain
state, default-track preparation, buffer slot/memory bounds and actual media
snapshots. Menu dismissal invalidates short feedback while explicit listening
keeps its own generation; room/account/background/mute changes invalidate both.
The affected engine, controller, sheet and focus/navigation regressions are
included in the [90-test selected receipt](issue-22/phase-5/validation.json).

`object-lifecycle.spec.ts` checks real concurrent partner writes, delayed replies,
sign-out, transfer/store/sale, production modern/legacy copies, eight looks and
bounded renderer/audio/bus counts. Its common native-audio/fixture helpers are in
`object-helpers.ts`. Development diagnostics are read-only counts, not exposed in
production. The selected rotation, room-style, general offline and real v1-client
upgrade cases complete 26 distinct journeys across the two engines. Windows
WebKit audio limitations remain explicitly recorded. See [results and review](ISSUE_22_PHASE_5_LIFECYCLE.md).

Retain successful report entries before constructing a remaining list. Nested
suite separators must also use ASCII `>` in `--test-list`; confirm the exact list
with `playwright test --list` before starting services. Do not treat a list-only
report as executed evidence. Keep physical iPhone review and the later exact-
commit full pre-PR gate separate from these targeted results.

## Issue #22 delivery gate

The full gate includes `objects:check` (also in fast checks) and the standalone
populated object-state upgrade/race rehearsal (full only), after the independent
Supabase upgrade groups and before browsers. The rehearsal accepts `--output`;
the gate uses ignored `frontend/test-results/object-state-gate` so Phase 2's
committed receipt is never rewritten during exact-tree verification. Every SQL
suite still runs in the ordinary SQL stage. Art lint/format include the original
object generators, and format checks include the new runtime files.

`npm run objects:check` uses the existing art interpreter through the portable
art wrapper; `npm run objects:sync` regenerates intentionally edited recipes.
The full production build uses `vite.e2e.config.ts` (`envDir:false`) with explicit
public loopback values. It does not load personal dotenv. These changes do not
start hosted jobs or omit existing suites. See the
[issue #22 handoff](ISSUE_22_PHASE_6_HANDOFF.md) and the exact ignored gate receipt
for results; this documentation was prepared before verification.
