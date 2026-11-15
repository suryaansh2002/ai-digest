# Issue #7 Phase 1: room-style data foundation

Branch: `feature/7-area-switcher`. User authorized Phase 1 on 2026-11-06.
Status: **M1 complete** on 2026-11-06. The approved temporary database checks
passed, and the read-only preview was generated from their confirmed results.
All owned containers were removed and Docker Desktop was stopped. Phase 2
still needs the user's instruction before implementation begins.

## What changed

- Migration `0022_area_themes.sql` adds `areas.wall_key`, `floor_key` and managed
  `theme_revision`, plus `rooms.area_theme_contract_version = 1`.
- Existing living-room styles are backfilled from their original house fields.
  Other rooms and new paid rooms start with the existing default pair.
- `set_area_theme(p_room, p_area, p_wall_key, p_floor_key, p_expected_revision)`
  validates authentication, membership, room ownership, expansion rollout and
  free catalogue key kinds. It saves the whole pair or rejects it atomically.
- Real changes advance a server-managed revision once. No-ops keep it stable;
  stale revisions conflict, and exhaustion is rejected without partial changes.
- Database triggers translate legacy living-room PATCHes into the canonical
  area record and mirror new living-room saves to the legacy house fields.
  Distinct-value predicates prevent recursive updates and double increments.
- The new frontend contract distinguishes legacy, supported and invalid data.
  Unknown future style keys are preserved, not converted into asset paths.
- The immutable temporary-draft contract captures user, session scope, room
  visit epoch, house/area IDs and base revision. It changes no store or snapshot.
- The full local gate now gives this new populated-upgrade module its own
  process, keeping it separate from the fresh stack and other upgrade stacks.

There are no screen changes in Phase 1. The renderer, Shop controls, private
interactive preview, coordinated looks, copying and navigation remain in the
next phases. The optional type fields support older servers without changing
current house readiness or starting a new game.

```mermaid
flowchart LR
    O[Older living-room client] <--> H[House wall and floor fields]
    H <--> B[Validated compatibility bridge]
    B <--> A[Canonical living-room style and revision]
    N[New authenticated RPC] --> A
    N --> K[Independent Kitchen style and revision]
```

## Locking and permissions

Application writes lock **house then area**. Legacy PATCH already owns the
house row before its bridge reaches the living area; the new RPC takes the same
order. Catalogue choices are checked under shared row locks, in wall/floor order.
Concurrent new saves to one room cannot combine half of each requested style.
Legacy clients supply no revision, so their living-room writes retain existing
last-committed-write behaviour. Each such change advances the canonical revision;
a modern request based on the previous style is refused. Both client versions
converge on the same confirmed living-room pair.

Theme columns and revision are not directly writable by authenticated clients.
An invoker guard also rejects direct writes after an accidental column grant.
Private trigger/validation functions are not executable as public RPCs. Defaults
may be non-purchasable but must still be free wall/floor entries; paid future
themes require a later entitlement design and cannot be unlocked by this RPC.

Trusted maintenance must also lock the house first; direct area-first updates
that later need the living-room projection are unsupported. Prefer the member
RPC. Do not disable guards or reverse lock ordering in hosted maintenance.
The integration suite's revision-limit fixture temporarily changes a guard only
inside its disposable test transaction, restoring it before authenticated calls.

## Verification

Offline checks completed during implementation:

- 920 frontend tests / 94 files passed, including 27 new contract/draft cases.
- 29 backend migration-selection, local-gate and isolation/safety tests passed.
- Frontend lint, typecheck and formatting passed; Python Ruff checks passed.
- Production/PWA build passed. The private-preview UI is not wired in this phase.

Database acceptance completed under the user's temporary-service approval:

- Scratch Postgres: all **17 SQL suites passed**, including `area_themes_test.sql`.
- Fresh isolated Supabase: **176 integration tests passed**, including 18 new
  theme cases and the existing area/furniture regressions. Real JWT requests
  cover members, outsiders, anonymous
  access, direct writes, invalid/paid keys, no-ops, stale/exhausted revisions and
  concurrent new/new, old/new and purchase/theme requests.
- Separately owned 0021 baseline: **one populated-upgrade test passed**, covering
  migration, deliberate failed-migration
  rollback, field/identity/item/coin/pet/egg/post preservation, replay and creation
  after upgrade. Both legacy and modern writes continue afterward.
- Each stack stopped before the next run; all owned containers were removed.
  Docker Desktop, started for this task, was stopped afterward. No app server,
  browser or interactive preview was started. No hosted data was touched.

No full pre-PR gate or browser/app server is needed for this phase checkpoint.
The complete local gate remains mandatory before the eventual issue PR.

### Findings corrected during verification

The first fresh run stopped in the revision-limit test fixture: PostgreSQL
refused to re-enable its guard while deferred integrity events were pending.
The fixture now runs those checks before restoring the guard, within its owned
transaction. The following broad fresh run passed all 176 integration tests.

The populated-upgrade rehearsal then exposed a real migration defect: backfill
queued area-integrity checks before later ALTER TABLE statements, preventing
existing houses from upgrading. Migration 0022 now completes deferred checks
before later DDL. This changes timing only inside the migration transaction;
it does not disable integrity checks or alter application constraint definitions.
The corrected populated-upgrade/rollback/replay rehearsal passed (52.92 s).
The final broad fresh run passed all 176 cases (592.84 s), and all 17 scratch SQL
suites passed against that corrected migration.

Ignored logs: `frontend/test-results/issue-7/fresh-1.log`, `fresh-2.log`,
`fresh-3.log`, `upgrade-1.log`, `upgrade-2.log` and `sql.log`. Keep failed attempts
as evidence; only successful verification of the corrected implementation
establishes M1. The final frontend rerun is in `frontend-final.log`.

## Read-only results preview

The fresh test records sanitized, confirmed results for four steps:

1. Four starter rooms, all default styles.
2. An older client changes Living room; its area row follows once.
3. A new client changes Kitchen; the other rooms keep their styles.
4. A new living-room save also updates the fields read by the older client.

The shared wallet remains at 2,000 disposable fixture coins throughout. No auth
tokens, actor IDs, emails or live player data are exported. This is a data
walkthrough, not a screenshot of a shipped game screen.

Open the [read-only preview](issue-7/phase-1/preview.html) directly, or inspect
the [sanitized source data](issue-7/phase-1/data.json). No process needs to stay
running; close the file/tab when finished. The HTML contains no scripts,
embedded app or external dependencies. It was checked against the final test's
report and local links, without launching a browser. No browser rendering or
physical-device visual acceptance is claimed for this phase.

To regenerate after the disposable tests pass, from `backend/` run
`.venv/Scripts/python.exe -m integration.theme_preview`. It reads the actual
ignored test report and refuses to invent data if that report is missing.

| Final confirmed room | Walls | Floor | Revision |
| --- | --- | --- | --- |
| Living room | Wood panelling | Cream tiles | 2 |
| Kitchen | Mint | Grey stone | 1 |
| Bedroom | Original terracotta | Cream tiles | 0 |
| Bathroom | Original terracotta | Cream tiles | 0 |

The next checkpoint is Phase 2: connect the shared resolver and Shop to these
confirmed fields, then add private Try in room, coordinated looks, Copy style
and explicit Apply/Cancel with stale-request/conflict handling.

## Release and recovery boundary

Apply 0022 as one transaction; the CLI and scratch runner supply the transaction.
Its replay preserves saved styles/revisions. No hosted migration is performed
by Phase 1. Apply the migration before enabling Phase 2's per-room style UI.

Keep the legacy projection and additive columns if a client rollout needs to be
reverted. Do not drop room styles, downgrade capability values or reset revisions
to recover an older frontend. An operator-approved suspension can disable the
new UI/RPC while preserving confirmed data; existing room purchases and furniture
policies must not be repurposed as a theme-only pause switch.

Main synchronization: the design began on `982f780`. Before implementation,
reviewed main `ccb9560` (merged research PR #68) was merged as `9f65e49`. Planning
docs were preserved and reconciled. No unmerged character PR was copied here.
Phase 2 must use prototype-safe theme lookup and must preserve unknown stored
keys while rendering a safe fallback; the existing theme maps need that audit.
