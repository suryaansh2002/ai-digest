# Issue #1, Phase 1: upgrade rehearsal and compatibility contracts

Architecture: [ISSUE_1_HOUSE_AREAS_PLAN.md](ISSUE_1_HOUSE_AREAS_PLAN.md).
User approved the architecture and Phase 1 on 2026-11-01. The approved plan was
committed/pushed as `241876b` on `feature/1-house-areas`.

This checkpoint establishes a repeatable **before** state and the contracts for
Phase 2. It does not implement house types, room purchases or the area UI.
The SQL upgrade probes below are synthetic test migrations, not migration 0011.

Phase 2 update: the user approved 200-base Fibonacci pricing (200, 400, 600,
1,000, 1,600) in place of Phase 1's illustrative linear prices. The matrix below
now reflects that approved contract; Phase 1's verification totals stay historical.

## 1. What the owned fixture contains

The normal integration fixture still discovers and applies every migration.
Only `upgrade_stack` requests the exact prefix through `0010`. Missing or duplicate
migration versions fail before Docker starts; adding 0011 must not advance this
baseline. Each stack has its own generated project, loopback ports and temp folder.

| Home            | State                                                                                                                                        |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Existing nook   | Two members, Asia/Singapore timezone, mint/teal theme, 137 coins, four placed starters including a moved/flipped item, stored stool and food |
| Outsider home   | Different two-member household, America/Los_Angeles timezone, yellow/brick theme, 421 coins, separate populated inventory                    |
| Empty inventory | Paired home whose inventory is deliberately emptied by fixture administration                                                                |

Each populated home also has one pet, a hatched egg plus an unhatched egg,
photo-post metadata, a partner reaction, a synthetic push subscription and
arranged streak/reminder dates. Binary photos and push delivery are unnecessary
for a relational upgrade rehearsal and are not exercised here.

Create/join, buy/hatch, placement, themes, posts and reactions use real authenticated
HTTP where practical. Privileged SQL only arranges historical/business fixture
state or controlled failure probes. No hosted data, real media or personal dotenv
files are used.

`capture_home` records every existing field in rooms, memberships, items, pets,
eggs, posts, reactions, profiles and subscriptions, ordered by stable identifiers.
`assert_preserved` compares old fields and row counts while allowing new columns.
Future migration tests must separately assert their newly added fields and rows.

## 2. Existing-client contracts

| Request                                             | Baseline behaviour to preserve during the living-only transition |
| --------------------------------------------------- | ---------------------------------------------------------------- |
| `create_room(p_name, p_timezone)`                   | Create one shared house and existing starter furniture once      |
| `join_room(p_code)`                                 | Join the same house; preserve the two-member cap                 |
| `buy_item(p_room, p_item_key)`                      | Debit once and create one unplaced item                          |
| Item PATCH with `is_placed`, `tile_x`, `tile_y`     | Place without an area field in the old payload                   |
| Item PATCH with only coordinates or `flipped`       | Change those fields without replacing unrelated state            |
| Item PATCH with `is_placed=false`, null coordinates | Store the same item; do not lose ownership                       |
| House PATCH with `wall_key`, `floor_key`            | Preserve the starter living-room theme flow                      |

The pinned real-HTTP test characterizes purchase/place/move/flip/store/theme
payloads. Fixture creation/join exercise the original RPCs. Existing suites cover
rewards, pair limits, egg/food rules and concurrent spending.

The checked-in [version-1 snapshot](../frontend/tests/fixtures/legacy-snapshot-v1.json)
is independent of factories that will change with the future schema. IndexedDB
tests load and hydrate its layout, balance, members, pets, eggs, posts and reactions
without adding area IDs or overwriting the saved object. This proves current v1
behaviour; the v1-to-v2 adapter and reconnect mutation guards remain Phase 3 work.

## 3. Transaction and replay decisions

Use one transaction **per migration file**. An error must roll back both DDL and
DML and must not mark a failed migration as applied.

| Execution path              | Decision / evidence required                                                                                                                                            |
| --------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Pinned Supabase CLI         | `migration up --local` on the owned project; successful probe, actual SQL replay under a new rehearsal version, then injected division-by-zero                          |
| Scratch Postgres runner     | Add `psql --single-transaction` for migration files together with `ON_ERROR_STOP=1`; keep SQL suites outside that wrapper because they own BEGIN/ROLLBACK               |
| Scratch-style failure probe | Run those same psql flags in the owned Supabase container; assert added schema/column and wallet changes are all rolled back                                            |
| Hosted manual application   | Release operator must apply the complete migration in an explicit transaction using the reviewed deployment procedure; no hosted execution is authorized or tested here |

The CLI probes use only versions 9001/9002/9003 in the disposable project's copied
migrations directory. They add a test schema/column and marker backfill. After a
simulated partner edit, 9002 executes **the same SQL body again**; it must preserve
the edit and all captured old fields. 9003 changes balances, adds a table and
fails; its DDL, DML and migration-history entry must roll back together.

Probe files and ledger entries are cleaned only inside that run's owned project.
They never enter `backend/supabase/migrations/`. The full real migration's
upgrade, receipt, policy and replay assertions belong in Phase 2.

The CLI can report SQL failures on stdout as well as stderr. Diagnostic handling
must retain both streams with the existing token/key/database-URL redaction;
otherwise an expected database error is hidden behind a generic command failure.

## 4. Purchase and capacity contract for Phase 2

Rehearsal inputs are in
[house_type_contracts.json](../backend/integration/fixtures/house_type_contracts.json).
They contain the accepted starter-cottage caps, a synthetic larger policy with
two starter bedrooms/bathrooms, approved Fibonacci pricing and an integer-overflow case.
The larger type is a test input, not another property offered to players.

| Case                                        | Required outcome                                                                                        |
| ------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| New cottage                                 | Four free starters, six-room total cap; living 1, kitchen 1, bedroom 3, bathroom 2 maxima               |
| Last allowed room                           | Purchase succeeds once, consuming one total and one template slot                                       |
| Total already six, bedroom below three      | Reject as house full; no debit, area or receipt                                                         |
| Bedroom already three, total below six      | Reject as template limit; no debit, area or receipt                                                     |
| Starter or purchased room renamed           | Same template count and pricing history                                                                 |
| Missing rule or unavailable template        | No purchase; never interpret absence as unlimited                                                       |
| Larger synthetic policy                     | Numbered starter slots support two free bedrooms; no one-starter-per-template uniqueness                |
| First/second paid bedroom                   | Approved base 200: charge 200/400, independently of other templates; later 600/1,000 in a larger policy |
| Not enough coins                            | No debit, new area or receipt                                                                           |
| Price, ordinal or policy changed            | Stale quote; require explicit reconfirmation, never silently increase charge                            |
| Same request retried after success          | Return original receipt even if that purchase filled the cap or prices changed                          |
| Request ID reused with changed intent/actor | Reject; do not create another room                                                                      |
| Response lost after commit                  | Reconcile the persisted request ID; do not send a new purchase                                          |
| Failure after debit                         | Debit, area and receipt all roll back                                                                   |
| Overflow, e.g. 2147483647 + 1               | Reject before mutation; no negative/wrapped coin price                                                  |

Do not write a duplicate Python/TypeScript purchase engine merely to test these
examples. Phase 2 tests must call the real SQL/RPC implementation and inspect
persisted wallet, room and receipt state.

Concurrency tests should reuse the existing held-house-row-lock harness and
bounded database polling. Exercise both partners competing for the last total
slot using different templates, the last template slot, same-template quote
changes, item/egg spending and photo rewards. Lock the house before reading owned
counts and price history. At most one last-slot purchase can commit.

## 5. Room loading and old-client release gate

Lists must use assigned policy and actual rows, not a fixed array of four/six.
Use deterministic ordering, complete pagination when needed and explicit cache
completeness. The synthetic larger fixture supplies enough valid rooms to cross
small test page boundaries. Implementation proofs remain Phase 2/3 tests.

Source review found the existing PWA uses a voluntary update prompt in
`UpdateBanner.tsx`. An old renderer has no area ID and will show furniture from
other areas. An update banner alone is not a sufficient release gate.

Required transition:

1. Apply additive schema while expansion/non-living editing remains disabled.
2. Ship the area-aware client and verify both partners' installed clients update.
3. Before enabling multiroom use, enforce old-write rejection at the database and
   verify baseline-client writes cannot silently modify the upgraded layout.
4. Test a sleeping tab, reconnecting offline partner and pending purchase before
   opening the gate. Recover only to an area-aware client after non-living data exists.

Recommended engineering option to validate in Phase 2/3: a versioned placement
RPC for the updated client, with direct legacy item PATCH allowed only during
the living-only window and rejected once the house enters multiroom mode.
The new RPC must check membership, full placement/area invariants and preserve
existing ownership grants. Define the exact rejection/error and enablement path
before shipping. This is an implementation gate, not a claim that the old bundle
can be remotely forced to reload or will display a new error screen.

If that proof is unavailable, keep expansion disabled. The current Phase 1
fixtures and passing old-schema tests do not establish multiroom rollout safety.

## 6. Reproduce this checkpoint

Use the pinned runtime and dependencies in [TESTING.md](TESTING.md). From backend:

```sh
python -m pytest -q tests/test_migration_selection.py
python -m pytest -c pytest-integration.ini integration/test_house_upgrade_baseline.py -s --junitxml=test-results/house-upgrade-baseline.xml
```

From frontend:

```sh
npm test -- db-test-runner snapshot-storage
npm run test:db
```

The normal full integration command automatically discovers the rehearsal tests.
Actual pass/fail totals, any failed first attempt and final verification commands
belong in the main plan's results ledger. No new feature implementation is claimed
by the fixture data or this contract matrix.
