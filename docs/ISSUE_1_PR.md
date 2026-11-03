Couples can now use four free starter rooms and buy permitted additions with
their shared coins. A starter cottage has six spaces total, with template limits
of living 1, kitchen 1, bedrooms 3 and bathrooms 2. Additions use independent
200-base Fibonacci prices per template/house; names do not change template or
price history. Purchases require an explicit quote and survive interrupted
responses through persisted request IDs and immutable receipts.

Closes #1.

## Implementation

- Migration **0011_house_areas.sql** adds versioned, immutable published house
  policies, starter layouts, areas, purchase receipts and same-house placement.
  Quotes/purchases enforce caps and prices under the shared house lock; furniture
  placement uses a restricted full-state RPC. Geometry validation remains in the existing client. Existing house/membership/RPC names
  remain compatible during the living-only window.
- The client supports room list/switch/name/purchase, device-local selection,
  room-specific furniture/collision and presence with visit epochs. Pets continue
  in starter living-room slot 1 when their host views another room.
- Version 1 saved houses open read only without invented area IDs. Complete
  version 2 snapshots retain policy, rooms, selection and item associations.
  Mutations wait for matching live identity/house/area context.
- Pending purchases block new intents until a receipt or definitive rejection
  resolves them. Auth, rate-limit and gateway errors retain the original request;
  explicit retry cannot create a second charge.

The approved design includes minimum usable navigation here. Richer navigation
and per-room themes remain #7; new art #2, garden #9 and pet roaming #15 remain
separate. Additional property ownership/types are tracked in #27. Existing
earning rules, house-owned inventory and exactly-two-person membership remain.

## Validation

Local verification passed:

- Frontend: 350 unit/component tests, format/lint/typecheck and production/PWA build.
- Backend: 105 unit tests, Ruff lint/format, 100% application line/branch coverage.
- Database: eleven migrations, six SQL suites, 96 fresh integration tests and five populated-upgrade/baseline checks.
- Browser: 21 distinct passing journeys in each engine. Chromium passed the full suite; WebKit's 20 existing cases passed, and its corrected upgrade case passed in the final both-engine rerun (2/2).
- All sixteen historical defect regressions remain ordinary passing assertions.
- Temporary test stacks and app/API servers stopped; interactive preview stayed off.

Room recovery explicitly verifies the retained request after reload, with
background Realtime reconciliation paused. Pet liveness accepts its actual sleep
timer advancing; resize input waits for settled tile coordinates (reusing
Suryaansh's test-only fix). Targeted both-engine room and pet/resize reruns pass
6/6 and 4/4. The Docker readiness probe allows thirty seconds on cold runners.

The final WebKit correction uses genuine offline activation of the waiting service
worker instead of a page route that did not intercept its controlled requests.
Remote CI must also pass on the PR head; local results do not replace it.
Evidence and limitations are in [the acceptance record](https://github.com/suryaansh2002/pocket-home/blob/feature/1-house-areas/docs/ISSUE_1_PHASE_4_ACCEPTANCE.md).

The browser suite exports/builds the actual recorded old client, exercises mixed
clients and old-write rejection, and updates its real PWA/version 1 cache. The
browser CI checkout fetches full history for that pinned baseline.

## Manual schema and rollout requirement

Expansion defaults **off**. This PR does not apply hosted SQL or enable a house.
Follow [the release checklist](https://github.com/suryaansh2002/pocket-home/blob/feature/1-house-areas/docs/ISSUE_1_RELEASE_CHECKLIST.md):

1. Coordinate Vercel's automatic main deployment; hold promotion if needed. Apply
   the full reviewed migration in one transaction before exposing the new client.
2. Deploy the area-aware client and verify both partners' installed PWAs, open
   tabs and sleeping/offline clients update. The database guard protects writes;
   it cannot force an old renderer to reload or separate furniture by room.
3. Enable a specific house only as a separately authorized operator action, then
   smoke-test purchase/retry, naming/switching, furniture, wallet, pets and offline.
4. After paid/non-living data exists, keep the legacy-write block enabled and
   recover only to an area-aware client. Pause purchases through template
   availability if necessary; do not flatten/drop paid rooms, receipts or items,
   or turn off the house flag to accommodate old clients.

Physical iPhone checks and hosted release remain separate from browser WebKit.
Core room functionality uses Supabase and requires no FastAPI deployment here.
