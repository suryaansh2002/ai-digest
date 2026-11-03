# Issue #1, Phase 4: acceptance and review evidence

Phase 4 was authorized on 2026-11-01 (Asia/Singapore), including temporary test
services run sequentially and stopped afterward. The interactive preview remains
deferred. Work continues on `feature/1-house-areas`, based on Phase 3 `d96e9c7`.

## Acceptance coverage

| Contract                                                                                                                          | Evidence                                                                                                |
| --------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| Starter rooms, published policies, total/template caps, receipts, independent Fibonacci prices, authorization and atomic spending | `backend/integration/test_house_areas.py`, `backend/supabase/tests/house_areas_test.sql`                |
| Simultaneous room/item/egg spending, reward and last-slot races                                                                   | House-area integration cases and `backend/integration/test_concurrency.py`                              |
| Populated upgrade, injected failure, actual SQL replay and preserved data                                                         | `backend/integration/test_house_areas_upgrade.py`, `backend/integration/test_house_upgrade_baseline.py` |
| Buy, rename, enter, room-specific furniture/collision and 104-room pagination                                                     | `frontend/e2e/areas.spec.ts`, area/item unit and component tests                                        |
| Avatar room/visit isolation, switch cleanup and living-room pet continuity                                                        | Area-presence unit tests, area/room/pet browser journeys                                                |
| Actual old/new client compatibility and real PWA/cache transition                                                                 | `frontend/e2e/upgrade.spec.ts`                                                                          |
| Offline cold start, complete v2 selection, sign-out isolation and SW update                                                       | `frontend/e2e/offline.spec.ts`, snapshot/session unit tests                                             |
| All sixteen previously fixed defects                                                                                              | Ordinary regressions mapped in [TESTING_DEFECTS.md](TESTING_DEFECTS.md)                                 |

The new compatibility journey exports the exact recorded baseline commit
`1ab17978bf76e6e0899cd1a099fdc90b9d5a02cc`, builds its unmodified client code and
serves it on the owned production origin. One partner uses this old UI and the
other uses the current client. Pairing, furniture purchase/place/move/flip/store,
re-placement and living themes must work while expansion is false. An offline
old partner's placement is then rejected after the house expands. Updating the
real service worker after installing its update and going offline restores the actual v1 cache read only;
an offline reload preserves it, and live reconnect resolves real room IDs and a
complete v2 copy with the same item IDs.

Only explicit tracked client/guide paths can be exported. Tests reject symlinks,
dotenv, escaping/unapproved paths and dependency-lock changes. A path-traversal
regression was first reproduced and then fixed. Browser CI fetches full history
so a missing pinned revision fails visibly rather than skipping compatibility.
The existing production server is reused; no extra preview server is added.

## Results

| Check                                | Result                                                                                                                                 |
| ------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------- |
| Frontend unit/component              | 350 tests / 45 files passed; 64.02% lines, 63.08% branches                                                                             |
| Frontend format/lint/typecheck/build | Passed; production/PWA build succeeds                                                                                                  |
| Backend unit/static                  | 105 passed; Ruff lint and format pass                                                                                                  |
| Fresh Supabase                       | 96 passed; `backend/test-results/phase4-integration.xml`                                                                               |
| Populated upgrade/baseline           | 5 passed; `backend/test-results/phase4-upgrades.xml`                                                                                   |
| Scratch database                     | All eleven migrations and six SQL suites passed                                                                                        |
| Complete Chromium/WebKit journeys    | Chromium 21/21; WebKit 20/21 initially, then corrected upgrade case passed in both engines (2/2); 21 distinct passing cases per engine |

Ignored local reports are regenerated by the documented runners; they are not
committed as binary evidence. Browser reports retain room-list and confirmation
screenshots for review. Commands are in [TESTING.md](TESTING.md), and the main
[phase tracker](ISSUE_1_HOUSE_AREAS_PLAN.md) records the checkpoint.

## PR and release gates

Phase 4 delivers one draft PR from this existing branch, with migration 0011 in
the title and `Closes #1` in its body. The prepared description is
[ISSUE_1_PR.md](ISSUE_1_PR.md). Current PR/CI evidence belongs to the
[branch's PR checks](https://github.com/suryaansh2002/pocket-home/pull/34):
all six jobs must pass on its current head before the M4 gate is satisfied.
Local results do not substitute for those remote checks.

Main and migration allocation are rechecked before publication. The branch
already contains current main; no history rewrite is needed when it remains so.
The minimum switch/name/purchase scope is supplied here; richer navigation and
per-room themes remain #7. Future properties remain #27. No issue edits or
messages to other developers are performed as part of acceptance.

Phase 5 still requires Suryaansh's approval, release coordination and separate
hosted-migration/enablement authorization. Follow
[ISSUE_1_RELEASE_CHECKLIST.md](ISSUE_1_RELEASE_CHECKLIST.md). Expansion stays off
by default. After paid/non-living data exists, preserve the old-write block and
recover to an area-aware client; pause template availability rather than reopening
legacy placement. Furniture geometry remains validated by the existing client;
the database enforces ownership/area associations and the purchase economy.

New art, per-room themes and pet roaming remain follow-ups. Browser WebKit does
not certify physical iPhone installation, camera, suspension or push delivery.
No hosted changes, user spending or physical-device results are claimed here.

The superseded WebKit upgrade failure was in the outage injection: a page-level route did not intercept its service-worker-controlled requests. The final case installs the waiting worker, goes genuinely offline before accepting the update, verifies read-only v1 restoration and a cold reload, then reconnects to v2. No assertion was skipped or marked as an expected failure. Final browser evidence: `frontend/test-results/phase4-chromium.xml`, `phase4-webkit.xml` and `phase4-upgrade-final.xml`. All owned containers and test servers were confirmed stopped.

The first backend CI run exposed a unit/integration dependency leak: importing the exporter through `local_stack` required `psycopg`, absent from the unit-only job. The exporter now computes its own repository path using the standard library. A bounded child-process regression first reproduced the failure with database imports blocked, then passed with the fix; all 105 backend tests pass locally. The same draft PR carries the correction.

## CI stability follow-up

The earlier WebKit CI run reported a diagnostic health request cancelled by
reload. Room/recovery journeys now use the normal view, pause Realtime until the
explicit receipt read, dismiss the iPhone install hint through its button, and
arrange the synthetic large policy before cold loading. The retained purchase
must now be checked after reload; it is not allowed to disappear through an
automatic reconciliation shortcut. All six affected room cases pass locally.

Pet continuity checks foreground the intended host and observe either movement
or its real idle/sleep timer advancing. A sleeping pet can remain stationary for
sixteen seconds; its diagnostic timer makes that legitimate state observable.
The guest is foregrounded before checking its synchronized position. Both-engine
pet and resize reruns pass (4/4). The resize stabilization reuses Suryaansh's
`3bd5479`, cherry-picked as `8023784`, preserving author credit and the original
width/movement assertions. His branch was not changed.

A cold CI runner also exceeded the Docker probe's five-second limit before any
stack existed. That bounded readiness probe now allows thirty seconds. Browser
assertions retain zero configured retries; remote results are evaluated on the
latest PR head, with superseded failed attempts retained in Actions.
