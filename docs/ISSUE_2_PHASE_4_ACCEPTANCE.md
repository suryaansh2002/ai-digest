# Issue #2, Phase 4: visual and regression acceptance

Branch: `feature/2-room-art`. Phase 3 commit `9e4b7c6` is pushed.
This records Phase 4 at `87cd6ee`; latest-main/price changes and current PR status
are recorded in [the PR handoff](ISSUE_2_PR_HANDOFF.md).
Phase 4 and temporary isolated test services were approved on 2026-11-03.

**Local automated and visual acceptance complete (M4).** The four furnished
illustrations, all 113 shop icons, production PWA/offline flow and relevant
regressions pass. All temporary services are stopped. Physical iPhone review
remains unperformed and is listed below. No hosted changes or interactive
preview were made.

## What this phase proves

```mermaid
flowchart LR
    Catalogue["113 additions + 50 original entries"] --> Shapes["Floor, wall, rugs and tall pictures"]
    Shapes --> Examples["Four furnished review layouts"]
    Catalogue --> Purchase["Buy and place through the app"]
    Purchase --> Partner["Partner sees saved changes"]
    Partner --> Saved["PWA caches images and house snapshot"]
    Saved --> Offline["Offline reload draws the same items"]
    Offline --> ReadOnly["Writes disabled; reconnect restores controls"]
```

The illustrations use production catalogue definitions, `FurnitureLayer`,
`CatalogIcon`, `Avatar`, and the existing wall/floor frame functions. The fixture
never writes to a database. Their theme pairings are labelled illustrative:
the app still saves wall/floor choices only for the living room (#7).
Study remains a furniture collection/a decorated bedroom, not a fifth template.

## Checks and evidence

| Check | Result |
| --- | --- |
| Four layouts: placements, connected paths, avatar space and picture bounds | Four unit cases pass |
| New furniture depth, tall-image hit testing, flip and cleanup | Targeted regression passes |
| All 113 registered frames and icons; four room renders; 390px-width rendering | Chromium and WebKit pass |
| Full frontend suite, lint, formatting, typecheck and build | 395 tests / 53 files pass; lint/format, typecheck and production/PWA build pass (51 precache entries; existing bundle-size warning) |
| Reproducible exporter and catalogue checks | Eight exporter tests, 113-sprite no-write export check and 163-entry catalogue check pass |
| Scratch SQL suites | All seven suites pass after eleven migrations and the generated catalogue |
| Full-app Chromium/WebKit regression run | 20 distinct checks pass across regression and targeted runs: 18 existing room/decor/offline journeys plus two corrected production-offline checks |
| Production offline images, cached notice, wallet and read-only behaviour | Both browsers pass; offline screenshots inspected; atlas hash and credits verified, seven items/195 coins retained, no offline PostgREST writes |
| Owned container/server/browser cleanup | Disposable accounts/rows/uploads cleaned; each stack stopped. Zero running containers before stopping the test-started Docker Desktop engine; no owned app/browser processes or port 4179 listener remain |
| Physical iPhone review | Not run; use the checklist below |

The production test buys a fridge, wall cupboard and bath mat with shared coins,
places them in the kitchen, flips the fridge, and verifies partner updates.
It checks the service-worker-cached atlas against the pinned SHA-256, verifies
cached creator credits, waits for the actual saved snapshot, then reloads offline.
The kitchen retains those saved items, with edit/purchase actions disabled and
no PostgREST writes. Both offline screenshots show the flipped fridge, cupboard
and rug. Walking/layer rules are covered by placement and layer regressions;
the production test deliberately uses no development-only inspection hooks.
Reconnection preserves the wallet/items.

The shared offline setup helper preserves the existing four-item default and
also supports saved copies containing purchases.

The [browser result index](issue-2/phase-4-browser-results.json) records each
passing browser/journey and which run supplied it. The original regression run
had 18 passes and two failures in the new test harness; the corrected production
test then passed separately in each browser. This is local evidence; hosted CI
and reviewer approval remain Phase 5.

![Production offline kitchen in Chromium](issue-2/phase-4-offline-chromium.png)

[Production offline kitchen in WebKit](issue-2/phase-4-offline-webkit.png).

## Furnished examples

All four illustrations use valid placements and leave connected paths. The avatar
shows the native scale. These are review fixtures rather than new saved themes.

### Kitchen

![Furnished kitchen illustration](issue-2/phase-4-kitchen.png)

### Bedroom

![Furnished bedroom illustration](issue-2/phase-4-bedroom.png)

### Bathroom

![Furnished bathroom illustration](issue-2/phase-4-bathroom.png)

### Study

![Furnished study illustration](issue-2/phase-4-study.png)

[All 113 real shop icons and prices](issue-2/phase-4-all-shop-icons.png) and the
[390px kitchen illustration](issue-2/phase-4-kitchen-phone.png) were inspected.
Both browsers render the same native furniture and tile coordinates; fixture
caption fonts can differ across the test platforms.

## Findings addressed during verification

- The draft bedroom layout trapped floor pockets. Moving the bed/nightstands
  and vanity preserves connected paths; the placement validator now verifies
  all four examples rather than bypassing its rules.
- The Node browser-test loader requires the JSON import attribute when reading
  the real catalogue. `itemSheets.ts` now declares `with { type: 'json' }`;
  renderer tests pass with this standard import. See the
  [Node 22 module documentation](https://nodejs.org/download/release/v22.16.0/docs/api/esm.html#json-modules).
- Standalone review fixtures now include the three layout utility classes used
  by the real icon renderer, so icon centering matches the app. A bounds check
  protects all 113 displayed crops.
- The first production test attempted development-only store/scene inspection.
  It now asserts those hooks are absent and uses visible UI, the isolated
  database, the native saved snapshot and a canvas-coordinate helper. Fixture
  setup reloads after the administrator changes house availability; taps account
  for the placement tool's centering of wide footprints. Both corrected cases
  pass. No product feature was changed to accommodate the test.

## Reproduce the checks

From `frontend/`, after process approval and the existing test setup:

```sh
npm run test:art:browser
npm run e2e -- areas.spec.ts decorate.spec.ts room-art.spec.ts room-art-offline.spec.ts offline.spec.ts --project=chromium --project=webkit
```

Use `npm.cmd` in PowerShell. Browser jobs use one worker; the standalone fixture
and disposable Supabase run sequentially. The existing coordinators clean their
owned servers, containers and test accounts. Ordinary unit/lint/build commands
and exporter setup are in [TESTING.md](TESTING.md).

## Physical iPhone review (manual)

Record the release build, device, iOS version, date and outcome. WebKit and
phone-width screenshots do not substitute for these results.

| Check | Result |
| --- | --- |
| Buy and place a tall fridge, wide bath/rug and wall cupboard with touch controls | Not run |
| Move, flip and store new artwork near room edges; verify selection and overlap | Not run |
| Review text, icons and artwork in portrait/landscape on both phones | Not run |
| Open the saved furnished room from Home Screen in airplane mode; reconnect without losing purchases | Not run |

The broader [device checklist](TESTING_DEVICE_CHECKLIST.md) still applies.

## Next checkpoint

Automated/visual acceptance and cleanup are complete. Stop before Phase 5.
Phase 5 prepares the single issue PR and release handoff, including stale-client
compatibility, reviewer/CI outcomes and hosted catalogue deployment steps.
Hosted SQL, deployment, physical-device outcomes, reviewer approval and merge
must be recorded only when actually performed.
