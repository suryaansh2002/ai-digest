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
npm test
npm run test:coverage
npm run build
```

`npm test` and `npm run test:coverage` are alternative runs of the same tests.
`npm run test:watch` runs them interactively. They require no `.env.local`, running
server or Supabase account. Standalone `vitest.config.ts` disables dotenv loading
and supplies dummy settings. Unexpected `fetch` calls fail unless explicitly
mocked. Browser isolation is handled by its separate coordinator below; the
ordinary development server still uses your application configuration.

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

CI runs lint, frontend/test type checks, formatting checks, frontend/backend
coverage, the production build, scratch SQL suites and disposable Supabase
integration tests on PRs and pushes to `main`. Coverage and integration JUnit
reports are retained as GitHub Actions artifacts for 14 days.
Browser CI uses separate Chromium and WebKit jobs with disposable services.
Browser HTML/JUnit/JSON reports, traces and failure screenshots are retained for
seven days. Retries are disabled so intermittent failures remain visible.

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
