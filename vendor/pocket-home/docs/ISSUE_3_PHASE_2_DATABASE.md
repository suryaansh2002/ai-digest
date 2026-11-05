# Issue #3 — Phase 2: saved furniture poses

Date: 2026-11-04. Branch: `feature/3-furniture-rotation`.
Related: [approved plan](ISSUE_3_FURNITURE_ROTATION_PLAN.md).

## What this phase adds

The database can now save an item's direction together with its room, position,
placed/stored state and flip. One request saves the whole pose. An older request
cannot overwrite a newer partner edit.

```mermaid
flowchart LR
    Read["Read item at version 4"] --> Edit["Choose a complete pose"]
    Edit --> Save["Save pose expecting version 4"]
    Save --> Check{"Still version 4?"}
    Check -->|Yes| New["Save once; return version 5"]
    Check -->|No| Conflict["Reject; client must refresh"]
```

Rotation remains off. This phase supplies the database contract; the artwork,
Rotate button, client conflict recovery and partner Realtime handling come later.

## Schema and rules

Migration: `backend/supabase/migrations/0021_furniture_rotation.sql`. Latest main
`3b70ff7` was merged as `28d3246` before choosing 0021, preserving its migration
0020, pet interactions and existing purr/toss sound recipes. Released migrations
were not edited.

| Location | Added field | Initial value / purpose |
| --- | --- | --- |
| Owned item | `rotation` | 0; accepts only 0, 90, 180, 270 |
| Owned item | `placement_version` | 0; server-managed nonnegative integer |
| Catalogue | `allowed_rotations` | `[0]`; canonical ordered supported angles |
| House (`rooms`) | `furniture_rotation_enabled` | false; permits angle changes |
| House (`rooms`) | `furniture_contract_version` | 1; becomes 2 for modern-only writes |

Existing and newly purchased items start at zero. No item, coin, room, receipt,
price or starter grant is replaced. Versions increase only when the actual pose
changes; a current-version no-op returns the row without an UPDATE. Stale/future
versions fail even if the requested pose happens to match. Counter exhaustion
fails explicitly instead of wrapping or resetting.

Catalogue angles are generated from the same frontend catalogue and validated
pose resolver. Invalid metadata or missing artwork fails generation. The legacy
nine-column seed remains usable on pinned old-schema rehearsal stacks: its new
metadata tail runs only when `allowed_rotations` exists. All 163 current entries
retain `[0]`; reviewed alternate drawings are not registered in production yet.
Nonzero database tests use clearly synthetic, private catalogue keys.

## Placement API

`set_item_placement_v2` takes all nine named parameters, without an ambiguous
overload or optional partial update:

| Parameter | Meaning |
| --- | --- |
| `p_room`, `p_item` | House and owned-item IDs |
| `p_area` | Destination area ID; null for storage |
| `p_is_placed` | Whether the item is in a room |
| `p_tile_x`, `p_tile_y` | Required for placement; null for storage |
| `p_flipped` | Complete desired flip state |
| `p_rotation` | Complete desired supported direction |
| `p_expected_version` | Version the caller actually read |

It returns the authoritative `items` row. It checks membership, item ownership,
area ownership, pose shape, version, house policy and the catalogue allowlist.
It locks the house, then the item, then shares the catalogue row lock. Overlapping
partner edits using the same expected version have one winner.

Important errors include `item_placement_conflict`, `invalid_placement_version`,
`invalid_item_placement`, `invalid_item_area`, `unsupported_item_rotation`,
`furniture_rotation_not_enabled` and `furniture_client_update_required`.

Authenticated clients cannot PATCH pose/version columns or edit catalogue policy
and house rollout controls. Both table and older column grants are revoked.
Invoker triggers also reject direct authenticated writes if a future grant
accidentally reopens them; a client-supplied header/setting cannot impersonate the
definer RPC. Security-definer functions pin their search path and check membership.

The existing seven-argument `set_item_placement` still serves angle-zero edits on
contract-1 houses, using the same locks and managed versions. Pre-RPC clients must
update. Contract-2 houses reject the legacy RPC, including while rotation is paused.

## Safe pause and recovery

```mermaid
flowchart LR
    Default["Contract 1; rotation off"] --> Updated["Deploy capable clients to both players"]
    Updated --> Enabled["Contract 2; rotation on"]
    Enabled --> Paused["Contract 2; rotation off"]
    Paused --> Enabled
```

This phase does not deploy or enable any house. Later rollout must verify both
clients/PWAs understand rotated pictures before enabling nonzero angles.

Pausing blocks new angle changes while modern clients may move, store, re-place
or flip an item using its existing angle. Contract 2 cannot be downgraded to 1.
Catalogue policy cannot remove a facing used by any owned item, including stored
items. Catalogue removal waits for an in-flight pose save and rechecks the
committed usage. Keep the associated image files during recovery.

Bounds, overlap, avatar clearance and path connectivity remain client geometry
rules. This phase does not add a server collision engine or claim to resolve
cross-item geometric races.

## Verification and checkpoints

| Check | Result |
| --- | --- |
| Frontend suite | 734 tests / 78 files passed, two workers |
| Frontend static/generated/build checks | ESLint, TypeScript, Prettier, 163-row catalogue/guide consistency and production/PWA build passed |
| Backend unit suite | 174 passed; Ruff lint and formatting passed |
| Scratch PostgreSQL 16 | All 21 migrations and 16 SQL suites passed, including the reopened-grant regression |
| Fresh Supabase PostgreSQL 17 | Initial full run: 157 passed, one permission-status regression; corrected as described below |
| Focused fresh rerun | All 32 passed: 28 rotation cases and four direct-insert denial cases |
| Populated 0020 → 0021 upgrade | Passed: atomic rollback, preservation, real upgrade, replay and seed refresh |
| Frozen baseline / house-area upgrades | All five passed, with the two module stacks run sequentially |

The first full HTTP run exposed a guard returning generic SQLSTATE P0001 / HTTP
400 for a forbidden direct item insert. The trigger now raises permission-denied
SQLSTATE 42501 / HTTP 403. The existing access regression and all new rotation
cases pass on the corrected migration. Unaffected fresh-suite checks were not
repeated. The build retains its large-chunk advisory; backend tests report an
existing Starlette/TestClient deprecation warning. Neither caused a failed check.

The replay fixture initially removed the applied 0021 source before staging its
replay. It now retains both files for the CLI history check; the corrected
rehearsal passes without repairing or bypassing migration history.

Ignored local evidence: `backend/test-results/issue3-phase2-{frontend,unit,sql,focused,upgrade,old-upgrades}.*`
and `issue3-phase2-fresh.xml`; these contain results for disposable projects.

- Scratch SQL applies all 21 actual migrations, the generated catalogue and every
  SQL suite, including malformed angle arrays, grants, legacy guards, no-op/version
  rules, pause/re-place, privileged maintenance and version exhaustion.
- Real Auth/PostgREST tests cover member/outsider/anonymous boundaries, full-pose
  saves, denied PATCH requests, stale versions, forced overlapping partner edits
  and catalogue-policy lock contention.
- A separate populated-0020 upgrade rehearsal checks transactional rollback,
  preserved homes/items/areas/coins/receipts, restored old grants after failure,
  new grants after success, migration replay and seed refresh without resetting
  saved nonzero angles or paused contract-2 policy.
- Frozen 0010 and house-area upgrade rehearsals verify the shared seed remains
  usable before the new column exists. Their historic direct-PATCH behaviour is
  intentionally distinct from the fresh 0021 contract.

The user approved sequential disposable database services, at most five Supabase
containers at once. No app preview, browser or Realtime process was started for
this phase. Each scratch/stack runner cleaned its owned resources, including on
the failed runs. After completion, `docker ps` showed no running containers.
Docker Desktop was initially off; the instance started for these checks was
stopped through its CLI. A bounded Docker API check confirmed the engine pipe
was gone, and no Docker Desktop/backend processes remained.

**M2 complete.** Implementation and local verification are complete on the same
feature branch. Hosted SQL, enablement, a PR and Phase 3 remain separate steps.

## Next checkpoint

Review Phase 2 before Phase 3. Phase 3 hardens the shared audio engine and device
preferences: approved sound playback, volume, optional footsteps off by default,
mute/background cleanup, voice limits and duplicate suppression. New gameplay
call sites and rotation UI remain later phases.

Implementation references: [PostgreSQL triggers](https://www.postgresql.org/docs/16/sql-createtrigger.html),
[locking](https://www.postgresql.org/docs/16/explicit-locking.html),
[table/column privilege revocation](https://www.postgresql.org/docs/16/sql-revoke.html)
and [PostgREST functions/schema cache](https://docs.postgrest.org/en/stable/references/api/functions.html).
