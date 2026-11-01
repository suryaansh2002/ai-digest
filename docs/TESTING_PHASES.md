# Testing implementation tracker

This tracks the testing programme separately from the original product build phases.
All testing phases stay on `feature/testing-foundation` in
[PR #20](https://github.com/suryaansh2002/pocket-home/pull/20). Track each phase
separately below, without creating additional branches or PRs. The user authorized
finishing the remaining testing work on 2026-11-01. Keep publication in the
existing branch and PR. Application fixes require separate authorization.

| Phase | Scope | Status | Branch / PR |
| --- | --- | --- | --- |
| 1 | Test configuration, isolation, fixtures, reliable runners, coverage and CI baseline | Implemented; awaiting review | `feature/testing-foundation`; [PR #20](https://github.com/suryaansh2002/pocket-home/pull/20) |
| 2 | Logic, frontend data/state, API authentication, retries, rollback and notification tests | Committed and pushed; awaiting review | Same branch and PR #20 |
| 3 | Database migrations, RLS, storage, rewards and concurrent operations | Committed and pushed; awaiting review | Same branch and PR #20 |
| 4 | Component regressions for forms, loading/errors, offline controls and photo interactions | Committed and pushed; CI passed | Same branch and PR #20 |
| 5 | Isolated two-user browser journeys, realtime, offline/PWA and browser CI | Complete; committed and pushed; awaiting review | Same branch and PR #20 |

Current follow-up: on 2026-11-01 the user authorized fixing all remaining tracked
defects in this branch/PR. See the approved-fixes section at the end; earlier phase
counts and open-defect statements below are historical snapshots.

## Phase 1: testing foundation

Application behavior changes are outside this phase. Existing tests are retained or
reorganized; new tests verify the testing infrastructure itself.

- [x] Declare a supported Node runtime and consistent commands.
- [x] Separate Node and DOM tests; discover TypeScript and TSX tests.
- [x] Establish controlled test environments, reusable fixtures and cleanup.
- [x] Make the database runner portable, bounded, fail-fast and self-cleaning.
- [x] Add frontend and backend coverage reports, including untested source files.
- [x] Include browser tests in TypeScript checks; align CI and formatting checks.
- [x] Document conventions, commands, coverage baseline and verification limits.

### Implementation log

- 2026-10-31: started on `feature/testing-foundation` at `6718bca`. Baseline:
  68 frontend tests and 16 backend tests. Current database runner hides SQL
  failures; default frontend tests use jsdom everywhere; backend tests can read
  personal settings. Docker was unavailable during the preceding review.
- 2026-10-31: added standalone Vitest configuration, Node/DOM projects, automatic
  store resets, controlled settings, outgoing HTTP guards and typed room fixtures.
  Split the mixed `phase6.test.ts` into behavior-named files. Backend tests now
  use fresh app/client fixtures, temporary working directories and cache cleanup.
- 2026-10-31: replaced the Bash runner with a portable TypeScript runner. It
  discovers all migrations (including the previously omitted profile backfill),
  preserves SQL failures, bounds startup waits and owns a unique container.
  Added runner and environment regression checks; enabled coverage artifacts and
  scratch database checks in CI. Validation is in progress.
- 2026-10-31: Docker Desktop started successfully. The portable runner applied all
  nine migrations and passed the five existing SQL suites against disposable
  Postgres. Added fresh-checkout instructions, fixture conventions and coverage
  documentation. Final quality checks and PR preparation are in progress.
- 2026-10-31: fresh virtual-environment verification exposed a missing Windows
  timezone database. Added a Windows-only test dependency on `tzdata`. Added an
  LF checkout policy so formatting checks behave consistently across platforms.
- 2026-10-31: final checks passed, including a clean npm install, a clean Python
  virtual environment and shuffled frontend tests with sentinel credentials in
  the parent environment. Implementation is ready for the Phase 1 review PR.
- 2026-10-31: opened [PR #20](https://github.com/suryaansh2002/pocket-home/pull/20)
  for review. Phase 2 remains planned until this PR is reviewed and merged.

### Validation

Verified locally on Windows with Node 22.22.2 and Python 3.12.7:

| Check | Result |
| --- | --- |
| `npm ci` | Passed from a clean dependency install |
| `npm run test:coverage -- --sequence.shuffle --sequence.seed=3102026` | 85 tests passed across 14 files; parent Vite settings were ignored |
| `npm run lint` / `npm run typecheck` / `npm run format:check` | Passed; browser files are included in type checks |
| `npm run build` | Passed; existing large-chunk warning remains |
| `npm run test:db` | All 9 migrations and all 5 SQL suites passed in disposable Postgres 16; no runner containers remained |
| `python -m pip install -r requirements-test.txt` in a clean virtual environment | Passed |
| `python -m pytest -q --cov --cov-report=term-missing --cov-report=xml --cov-report=html` | 24 tests passed in the clean environment |
| `python -m ruff check .` / `python -m ruff format --check tests` | Passed |
| `git diff --check` | Passed |

Coverage baseline, including untested application files:

| Suite | Lines | Branches | Scope |
| --- | --- | --- | --- |
| Frontend | 16.49% (279/1691) | 13.64% (184/1348) | All runtime TS/TSX under `frontend/src` |
| Backend | 83.67% (205/245) | 68.75% (22/32) | `pocket_home` package |

The lower frontend total exposes substantial untested UI, network/state and Phaser
integration code. It is a baseline, not a release-readiness claim. Phase 2 starts
with data/state workflows and API failure paths. Broad component coverage follows
in Phase 4.

Limitations: browser E2E and real Supabase services were not exercised in this
phase. The scratch SQL suites use stubs. Local backend checks use Python 3.12;
the GitHub Actions configuration targets Python 3.11. See the PR checks for the
current CI result. Starlette emits a dependency deprecation warning for its HTTPX TestClient;
it is visible and is not suppressed. No application source or database rules
were changed.

## Phase 2: logic and services

Extend focused tests for session loading, offline state, optimistic updates, photo
uploads, HTTP timeouts/retries, verified API authentication and notifications.
Add regression cases for confirmed failures. Any application fix needs explicit
scope and a test that demonstrates the defect before the fix.

- [x] Frontend HTTP authentication, timeouts and bounded retries.
- [x] Session loading, offline fallback and snapshot persistence.
- [x] Purchase/placement and theme rollback, pet operations and photo workflows.
- [x] Verified backend authentication, subscription ownership and upstream failures.
- [x] Notification services and webhook/job error containment.
- [x] Reproduce known defects explicitly; keep application fixes separate.
- [x] Run local quality gates and compare coverage.
- [x] User approval received to commit and push to the existing PR #20.

### Implementation log

- 2026-10-31: Phase 1 is committed and pushed (`0778eb2`, `7ef2b9f`), with all
  three CI jobs passing on PR #20. Phase 2 setup added the in-memory IndexedDB
  test dependency; no Phase 2 test implementation has been added.
- 2026-10-31: the user clarified that all phases must share one branch and PR.
  With approval, switched back to `feature/testing-foundation`, retained the
  uncommitted setup changes and removed the unused local Phase 2 branch. Further
  implementation awaits user approval.
- 2026-10-31: the user approved continuing Phase 2 on this branch. Implement
  and verify tests locally; keep application fixes, commits and pushes subject
  to separate approval. Network tests will exercise the real Supabase/HTTPX
  clients with controlled HTTP responses, and snapshot tests will use in-memory
  IndexedDB rather than a real browser database.
- 2026-10-31: added typed HTTP/data fixtures and suites exercising actual Supabase
  query construction, IndexedDB persistence, optimistic rollback, photo uploads,
  reactions and native notification subscription orchestration. Backend tests
  intercept the actual HTTPX transport and verify identity, subscription filters,
  server credentials, reminders and endpoint failure containment.
- 2026-10-31: reproduced four application defects and added executed expected-failure
  cases. See [TESTING_DEFECTS.md](TESTING_DEFECTS.md). Application code and database
  policies remain unchanged. Quality checks and coverage comparison are in progress.
- 2026-10-31: local verification passed: 163 frontend tests plus 3 executed expected
  failures, and 56 backend tests plus 1 strict expected failure. Frontend shuffle
  seed `3102027`, lint, formatting, type checks and production build passed. The
  implementation is ready locally; no Phase 2 commit, push or PR update has been
  made pending user approval.
- 2026-10-31: the user approved committing and pushing Phase 2 to PR #20 and
  continuing Phase 3 on the same branch.
- 2026-10-31: committed and pushed Phase 2 as `6a4c696` to PR #20; updated the
  existing PR description to cover both completed phases.

### Validation and coverage

| Check | Result |
| --- | --- |
| `npm run test:coverage -- --sequence.shuffle --sequence.seed=3102027` | 23 files; 163 passed and 3 expected failures (166 total) |
| `npm run lint` / `npm run typecheck` / `npm run format:check` | Passed |
| `npm run build` | Passed; existing large-chunk warning remains |
| `python -m pytest -q --cov --cov-report=term-missing --cov-report=xml --cov-report=html` | 56 passed, 1 strict xfail; existing dependency deprecation warning remains |
| `python -m ruff check .` / `python -m ruff format --check tests` | Passed |
| `git diff --check` | Passed |

| Suite | Phase 1 lines / branches | Phase 2 lines / branches |
| --- | --- | --- |
| Frontend | 16.49% / 13.64% | 29.68% (502/1691) / 27.07% (365/1348) |
| Backend | 83.67% / 68.75% | 100% (245/245) / 100% (32/32) |

Counts include the executed expected-failure cases. Coverage is a measure of code
execution, not proof that all behavior is correct. The four reproduced defects
are open in [TESTING_DEFECTS.md](TESTING_DEFECTS.md). Application source and SQL
rules were not modified. Real Supabase/Storage tests, browser E2E and physical
device checks were not run in Phase 2. Existing scratch SQL tests were unchanged;
their Phase 1 results are recorded above. Phase 2 was subsequently committed as
`6a4c696`, and its GitHub CI run passed.

## Phase 3: database integration

Use disposable local Supabase services for migrations, RLS and storage. Test
membership boundaries, atomic purchases, daily limits, rewards/streaks and
concurrent operations. Bring these checks into CI. Phase 1's scratch Postgres
runner remains a limited SQL check, not proof of full Supabase integration.

- [x] Add an isolated local Supabase harness with unique ports/project and cleanup.
- [x] Apply the actual migrations/catalog without Auth/Storage stubs.
- [x] Verify authentication, two-person pairing and outsider boundaries through HTTP.
- [x] Verify private Storage upload, signed URLs, downloads and deletion policies.
- [x] Verify rewards, daily limits, streaks and subscription ownership.
- [x] Exercise concurrent pairing, purchases, photo submissions, hatching and feeding.
- [x] Record reproduced defects and add integration checks to CI.
- [x] Run local quality gates and document limitations/results.

### Implementation log

- 2026-10-31: Phase 3 implementation approved. A separate local Supabase project
  is already running on this machine; the integration harness must create its own
  temporary project, select unused ports and stop only its own project. It must
  never read the application's personal `.env` files or use a hosted project.
- 2026-10-31: added a disposable Supabase harness using pinned CLI 2.122.0 and
  psycopg 3.3.6, real migrations/seeds and fresh Auth accounts. HTTP tests cover
  populated RLS boundaries, server-owned columns, Storage and signed URLs,
  rewards, timezone dates and pet readiness. Unit tests verify the local-target
  and project-cleanup guards.
- 2026-10-31: forced overlapping real transactions for pairing, purchases, daily
  photo limits, rewards, hatching and food consumption. Tested the actual backend
  reminder service against PostgREST, intercepting only external push delivery.
  Added a dedicated integration CI job with JUnit artifacts.
- 2026-10-31: reproduced REG-005 through REG-008: absent owner photo deletion,
  reaction-update self-reaction bypass, concurrent photo deadlocks (normal and
  seventh-day rewards), and duplicate concurrent reminders. Strict xfails accept
  only these observed symptoms. Application code and database rules are unchanged.
  Final verification is in progress.
- 2026-10-31: final local integration run passed: 42 passed and 5 strict xfails
  across 47 cases, in 195 seconds. Ran with invalid parent Supabase settings to
  check isolation; the harness used only its generated local project. A clean
  `npm ci` and pinned CLI invocation passed. Phase 3 remains uncommitted and
  unpushed pending user approval; Phase 4 has not started.
- 2026-10-31 (review, applied on top of Phase 4): fixed seven of the eight defects reproduced in
  Phases 1 to 3, REG-001 to REG-003 and REG-005 to REG-008 (application and database changes:
  migration `0010_testing_defect_fixes.sql`, `notify.py`/`supabase_admin.py`, `push.ts`, `quests.ts`,
  `session.ts`, `App.tsx`, new `LoadError`). Their markers were removed and the tests are now ordinary
  regressions; REG-004 and REG-009 to REG-013 remain open. Results with Phase 4 included: frontend 262
  passed and 7 expected failures (REG-009 to REG-013), 58.78% lines; backend 70 passed and 1 strict
  xfail at 100% coverage; SQL suites passed; integration 47 passed with no xfails. As a mutation check,
  hiding migration `0010` makes the REG-005 to REG-007 integration tests fail again. The Phase 4
  paragraph below that says no application source or SQL changed describes Phase 4 only. See
  [TESTING_DEFECTS.md](TESTING_DEFECTS.md) for each fix.

### Validation

Verified on Windows with Node 22.22.2, Python 3.12.7 and Docker Desktop:

| Check | Result |
| --- | --- |
| `npm ci --no-audit --no-fund` | Passed; local Supabase CLI reports pinned version 2.122.0 |
| `python -m pip install -r requirements-integration.txt` | Passed; psycopg binary 3.3.6 |
| `python -m pytest -c pytest-integration.ini -s --junitxml=test-results/integration.xml` | 42 passed; 5 strict xfails for REG-005 through REG-008 |
| `python -m pytest -q --cov --cov-report=term-missing --cov-report=xml --cov-report=html` | 69 passed; 1 existing strict xfail; backend coverage remains 100% lines and branches |
| Safety guard tests | 13 passed, included in the backend total; latest targeted run also passed |
| Frontend coverage, shuffled with seed `3102028` | 163 passed; 3 existing expected failures; coverage remains 29.68% lines / 27.07% branches |
| Frontend lint, type checks, formatting and production build | Passed; existing large-chunk warning remains |
| Backend Ruff checks / formatting for `tests integration` | Passed from `backend/` |
| CI workflow YAML | Parsed; separate integration job and JUnit upload configured |
| `git diff --check` | Passed |

The integration suite applies all nine real migrations and the catalog seed to
fresh local Supabase PostgreSQL 17. Source SQL and application behavior remain
unchanged. Privileged SQL arranges test conditions, while permissions and
business operations are asserted through authenticated HTTP. External push
delivery is intercepted. Integration failures were first reproduced without
xfail markers; the final markers accept only their specific observed symptoms.
An unexpected pass fails the suite and requires removing the marker.

Local integration cleanup succeeded after both failing and passing runs; the
unrelated local Supabase project was left running. The Phase 2 commit has passed
GitHub CI. Phase 3 was subsequently published as `0ca28ce`; its first CI run
exposed a scheduling race in the deadlock regression's barrier (strict XPASS on
Linux). Commit `70d61ea` adds a test-only advisory gate between the FK and reward
triggers. Both focused local cases reproduced the deadlock, and all four GitHub
CI jobs then passed. See [TESTING.md](TESTING.md) for commands, isolation and
limitations, and [TESTING_DEFECTS.md](TESTING_DEFECTS.md) for open defects.

This phase does not verify hosted database upgrades/version compatibility,
Realtime, deployed cron/webhooks, browser journeys or physical iPhone behavior.
The new expected failures document open bugs; they are not a release-readiness
claim. Next is Phase 4 component regression coverage, subject to user approval.

## Phase 4: component regressions

Use React Testing Library for user-facing interactions and error/loading states.
Cover offline controls, posting/reveal rules, reactions and form validation.
Keep helpers typed and test through accessible roles and labels.

- [x] Add React Testing Library, user-event, DOM matchers and effect cleanup.
- [x] Verify authentication/pairing form validation, pending states and errors.
- [x] Verify photo selection, previews, submission/retry, feed reveal and reactions.
- [x] Verify offline shop, pet and room-edit controls and pending operations.
- [x] Verify settings, notification states, loading and error recovery.
- [x] Record reproduced defects without changing application behavior.
- [x] Run shuffled tests, coverage and quality gates; update handover/results.

### Implementation log

- 2026-10-31: the user approved committing/pushing Phase 3 and starting Phase 4
  on the same branch. Phase 3 is published as `0ca28ce` in PR #20, whose description
  now includes all three completed testing phases. No additional branch or PR
  was created. Phase 4 will remain local pending approval to commit/push.
- 2026-10-31: added pinned React Testing Library 16.3.3, user-event 14.6.8 and
  jest-dom 7.0.1. DOM cleanup will unmount React effects before resetting stores.
- 2026-10-31: added 100 cases across 13 suites using real feature components and
  stores. Controlled HTTP/native boundaries exercise forms, photo workflows,
  feed reveal rules, reactions, shopping, pets, editing, settings, notifications,
  application routing, crash recovery and feedback timers. Application source
  and migrations remain unchanged.
- 2026-10-31: reproduced five additional defects (REG-009 through REG-013) in
  unmarked tests, then added seven executed expected-failure cases. CRLF guide
  parsing can exhaust the worker; its regression now uses a bounded child
  process, while guide component navigation uses the actual LF-normalized content.
- 2026-10-31: shuffled seed `3102029` passed: 256 passing tests and 10 executed
  expected failures, 266 total. Frontend coverage increased to 58.36% lines and
  59.71% branches. Lint/type checks passed. Clean dependency verification,
  production build and final documentation checks are in progress.
- 2026-10-31: clean `npm ci` verification and final shuffled seed `3102030`
  passed, including the actual hatch reveal/dismissal. Final frontend coverage is
  58.54% lines and 59.94% branches. Formatting, lint, type checks and production
  build passed. Phase 4 remains uncommitted/unpushed; Phase 5 has not started.

### Validation and coverage

Verified locally on Windows with Node 22.22.2:

| Check | Result |
| --- | --- |
| `npm ci --no-audit --no-fund` | Passed from a clean dependency install |
| Phase 4 additions | 100 cases across 13 suites: 93 pass and 7 executed expected failures |
| `npm run test:coverage -- --sequence.shuffle --sequence.seed=3102030` | 36 files; 256 pass and 10 expected failures, 266 total; no skipped tests or unhandled errors |
| `npm run format:check` / `npm run lint` / `npm run typecheck` | Passed |
| `npm run build` | Passed; existing large-chunk warning remains |
| `git diff --check` | Passed |
| Phase 3 publication validation | All four GitHub CI jobs passed on `70d61ea`, including full Supabase integration |

| Frontend metric | Before Phase 4 | After Phase 4 |
| --- | --- | --- |
| Lines | 29.68% (502/1691) | 58.54% (990/1691) |
| Branches | 27.07% (365/1348) | 59.94% (808/1348) |

Coverage includes executed expected-failure paths; it does not establish that
the thirteen tracked defects are fixed. No application source, SQL migration or
database policy was changed. The Phase 3 synchronization correction affects only
the disposable test database and has passed CI. Backend suites were not rerun
locally during Phase 4; their latest GitHub CI results are recorded above.

Phaser, realtime transport, PWA registration and native notification delivery are
controlled boundaries here. Guide component tests use the actual contents in LF
form; the known CRLF parser loop is contained in a separate process regression.
Phase 4 was subsequently published as `e01aace`; all four GitHub CI jobs passed.
Real browser validation and reload behavior follow in Phase 5 below; physical
iPhone photo orientation and installed PWA behavior remain device checks.

## Phase 5: browser journeys

The user approved publishing Phase 4 and clarified that Phase 5 should start next.
All implementation continues on `feature/testing-foundation` in PR #20.

- [x] Replace personal/live settings, fixed ports and server reuse with owned local services.
- [x] Add per-test account, room, upload and browser-context cleanup.
- [x] Exercise real pairing, presence, movement, inventory, photos and pets in two browsers.
- [x] Verify reconnect, production service workers, offline cold opens and sign-out privacy.
- [x] Add native form/API checks, failure artifacts and Chromium/WebKit CI.
- [x] Record defects, verify isolation/quality gates and document remaining device checks.

### Implementation log

- 2026-10-31: published Phase 4 as `e01aace`; all four GitHub CI jobs passed.
  User clarified that Phase 5 browser implementation should start next. All work
  remains on this branch in PR #20. The later instruction to finish remaining
  testing work is recorded below.
- 2026-10-31: replaced live credentials/admin SQL and fixed/reused servers with
  an owned local Supabase stack including Realtime, scoped fixture capabilities,
  fresh signup credentials, and isolated development/production Vite servers.
  A temporary source copy follows the repository's LF checkout policy and links
  the installed dependencies; the working tree and personal dotenv files are untouched.
- 2026-10-31: first Chromium smoke passed actual pairing, presence, avatar movement
  and resize. Reconnect exposed REG-014: missed room-wallet changes stay stale,
  because reconnect refreshes items/photos/pets but not the room row. Cleanup
  succeeded after both the passing and failing smoke cases.

- 2026-11-01: the user authorized finishing all remaining testing work. Fetched
  and fast-forwarded this branch to `b25402c`, preserving local Phase 5 work and
  merging the defect register. The reviewed remote fixes resolve REG-001 to
  REG-003 and REG-005 to REG-008; their tests now run as ordinary regressions.
- 2026-11-01: added production service-worker update acceptance, condition-based
  drag/collision checks, browser fixture authorization/unit guards, retained
  service logs and a physical-device release checklist. Full combined validation
  is in progress against the pulled source and all ten migrations.

### Validation and handover

Verified locally on 2026-11-01 with Node 22.22.2, Python 3.12.7, Docker Desktop
and the pulled source at `b25402c` plus Phase 5 changes:

| Check | Result |
| --- | --- |
| Initial full Chromium + WebKit browser run | 28 cases: 24 ordinary passes and 4 executed expected failures (REG-014 and REG-015 in each engine); no skipped cases or retries |
| Production PWA checks | Offline cold reload/recovery, sign-out saved-data removal and new-build update prompt/acceptance passed in both engines |
| Full real Supabase integration | 47 passed; no xfails; all ten migrations applied; 262.46 seconds |
| Shuffled frontend coverage, seed `1112026` | 38 files; 269 passed and 7 executed expected failures (276 total) |
| Frontend coverage | 58.78% lines (1000/1701); 60.17% branches (816/1356); browser execution is separate from this unit/component coverage |
| Full backend unit coverage | 81 passed and 1 strict xfail; 100% lines (254/254) and branches (34/34) |
| Scratch PostgreSQL 16 | All ten migrations and five SQL suites passed |
| Frontend formatting, lint, type checks and production build | Passed; existing large-chunk warning remains |
| Backend Ruff and fixture-control follow-up | Lint/format checks passed; 10 fixture-control tests passed |
| Pulled fixes CI | Existing four-job CI passed on `b25402c`, run `41171821436`; Phase 5 browser matrix is newly configured |

The source copy's linked font assets initially hit Vite's serving restriction.
The test-only Vite configuration now allows the installed dependency directory,
and the settings journey explicitly loads both real application fonts. A focused
Chromium/WebKit follow-up passed all four settings/form cases, including actual
font loading. Retained Vite logs contain no serving-allow-list failures. Formatting,
lint and type checks passed again after this test-only correction.

The browser coordinator cleaned all generated Auth users, rooms and uploaded
objects after the full run and stopped only its own Supabase project. The
integration stack also stopped independently. Reports contain synthetic data;
HTML, JUnit, JSON, traces/screenshots and retained service logs are configured as
CI artifacts. Chromium and WebKit run in separate CI matrix jobs with no retries.

Phase 5 adds test infrastructure, browser regressions, CI and documentation. It
introduces no application behavior or database policy fixes. The pulled reviewed
commit fixes seven previously tracked defects; nine remain open (REG-004 and
REG-009 through REG-016). Expected failures remain executable and unexpected
passes require removing their markers.

All five automated testing phases are implemented. The remaining release work is
physical iPhone/installed-PWA/camera/push verification in
[TESTING_DEVICE_CHECKLIST.md](TESTING_DEVICE_CHECKLIST.md), deployed webhook/cron
and hosted-upgrade checks, review of PR #20, and separately approved fixes for the
open defects. This test programme is not a declaration of release readiness.

- 2026-11-01: final local checks are complete, including the four-case font-loading
  follow-up in both engines. Cleanup left no generated test containers or volumes;
  the unrelated `applywise` stack remains running. Publishing all testing work on
  the existing branch and PR #20, then checking its six CI jobs.

- 2026-11-01: published Phase 5 as `552f4e6` and updated the existing PR #20.
  All five automated phases are complete on `feature/testing-foundation`.
  [CI run for the implementation](https://github.com/suryaansh2002/pocket-home/actions/runs/41263457099)
  and the PR's live checks show the publication results. The two new browser jobs
  validate Linux in addition to the local Windows verification recorded above.
  The physical-device checklist remains unperformed; the nine open defects are
  tracked separately and are not treated as passing release criteria.

- 2026-11-01: first Linux publication check passed frontend, backend, scratch SQL,
  real Supabase integration and Chromium. WebKit failed canvas resizing. Moving
  resize before the user-context switch did not resolve it. Read-only diagnostics
  confirmed an active/focused page and advancing frames: the container and scale
  parent grew, but canvas/game size stayed stale. An isolated unmarked case passed
  portrait-to-portrait resizing, then failed portrait-to-landscape resizing in
  WebKit; Chromium passed both. This is now REG-016, with its own WebKit-only
  expected failure after those prerequisites. Movement/presence remains an
  independent ordinary passing journey. No application code was changed.
- Before the approved fixes below, the browser suite had 30 cases: 25 ordinary
  scenarios and 5 executed expected-failure cases (REG-014/015 in both engines,
  REG-016 only in WebKit). The original 28-case result above is historical.
  The added orientation regression passed three Chromium controls and reproduced
  three WebKit expected failures in a single clean run (52.4 seconds), with no
  unexpected passes. Formatting, lint and type checks passed. The PR's live checks
  record the subsequent full Linux run after publishing this regression.

## Approved defect fixes after Phase 5

The user approved fixing REG-004 and REG-009 through REG-016 on 2026-11-01. All work
stays on `feature/testing-foundation` in PR #20; there is no additional branch or PR.

- [x] Remove expected-failure markers and reproduce all nine defects before fixes.
- [x] Contain malformed webhook records without HTTP 500.
- [x] Block offline editing/renaming in controls and the data layer.
- [x] Prevent duplicate pending hatch requests and allow retry after failure.
- [x] Recover thumbnails when renewed URLs arrive.
- [x] Normalize guide line endings and ensure parser progress on non-table text.
- [x] Refresh room state on reconnect and synchronize consumed inventory safely.
- [x] Refresh canvas dimensions after settled host layout; clean up the observer.
- [x] Retain ordinary regressions and extend boundary/retry/lifecycle coverage.
- [x] Finish local verification and publish fixes on the existing branch/PR.

CI publication results are available in [PR #20 checks](https://github.com/suryaansh2002/pocket-home/pull/20/checks).

Local reproduction: seven frontend failures, one backend malformed-record failure
and five browser failures, plus the passing Chromium orientation control. After
implementation, all six targeted browser cases passed without markers. The
orientation journey also checks return to portrait and pointer mapping after
rotation in the final full run. No new migration or subscription permission change
was introduced.

Final unit/component verification after pulling the launcher changes: 289 frontend
tests passed (39 files), shuffled seed `1112028`, and 86 backend tests passed. There are no expected failures or skipped
cases in either full run. Frontend coverage is 58.69% lines (1013/1726) and 60.14%
branches (836/1390); browser runtime checks are outside this coverage report.
Backend coverage is 100% lines (256/256) and branches (36/36). Formatting, lint,
type checks and production build passed. Full Chromium/WebKit verification passed
all 30 browser cases in 5.4 minutes, without skips, expected failures or retries.
Cleanup removed all fixture users, rooms and uploaded objects and stopped only the
owned project; the unrelated `applywise` stack remains running.

During verification, remote commits `5be69a4` and `82efb9d` were pulled in. Their
macOS `python3` launcher fallback, tests and refreshed project notes were preserved.
The combined frontend suite and quality checks passed after resolving the notes
merge. All sixteen tracked defects now have ordinary passing regressions; actual
iPhone/PWA/camera/push checks and deploying the updated frontend/backend remain
separate release work.
