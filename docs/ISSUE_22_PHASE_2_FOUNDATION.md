# Issue #22 — Phase 2 shared-state foundation

**Approved by the user; Phase 2 complete.** The user requested commit/push and Phase 3 implementation with efficient resource/token usage. No hosted migration was applied.

Phase 1 was approved, committed and pushed as `e7d9c74`. During Phase 2, current main `c28a7f7` was merged as `68a6594`, retaining the other developer's Edit-layout and bed/armchair views. Approved Phase 1 proofs are historical: they were not regenerated against changed main artwork.

## Review the results

Open the [read-only Phase 2 preview](issue-22/phase-2/preview.html). It displays actual disposable PostgreSQL results from [the SQL receipt](issue-22/phase-2/results.json), not a simulated partner screen. No server is needed.

```mermaid
flowchart LR
  Switch[Switch or channel/track selection] --> State[Object state revision]
  Move[Move, rotate or flip] --> Placement[Placement revision]
  State --> Merge[Merge each field group independently]
  Placement --> Merge
  Merge --> Saved[Confirmed inventory and v5 offline copy]
```

Actual verified sequence:

| Step | Power | State revision | Placement revision | Tile X | Coins |
|---|---|---:|---:|---:|---:|
| Populated upgrade | OFF | 0 | 1 | 3 | 175 |
| Owner switches on | ON | 1 | 1 | 3 | 175 |
| Migration replay | ON | 1 | 1 | 3 | 175 |
| Two partners race | OFF; other request conflicts | 2 | 1 | 3 | 175 |
| Switch races with a move | ON | 3 | 2 | 4 | 175 |

The switch and move both survive in this run. Another valid ordering rejects an outdated switch after the move, rather than overwriting placement. The harness asserts either correct serial outcome; it never accepts lost fields or a wallet change.

## What changed

- **Migration 0027:** additive house capability, server catalogue action/media rules, item `is_on`, nullable `media_key` and managed `state_version`; existing placement versions remain separate.
- **Secure setter:** `set_item_state` authenticates membership, locks house then item, validates placed/support/media/revisions and returns the canonical row. Explicit desired state, no blind toggles/retries. Piano remains an ephemeral local action.
- **Atomic lifecycle:** storing/transferring resets power OFF in the same placement transaction and retains selection; same-area moves preserve power. Both existing placement RPC generations use the guard.
- **Protected state:** managed revisions, column/function privileges, defence-in-depth triggers, invalid media rejection, overflow and in-use catalogue protection. No rewards, coin spending or membership changes through the setter.
- **Single-source capabilities:** `objectDefinitions.ts` and schema-aware generated catalogue SQL. All six lamps/fireplace have server capabilities; TV/player/piano definitions are reserved without adding purchases/artwork early.
- **Client writes:** one pending operation per item, validated responses, timeout/conflict reconciliation without resending, account/view scoping and no resurrection of a deleted item.
- **Version merge:** Realtime, inventory fetches, placement responses and optimistic rollback preserve the newest placement and object field groups independently. Identity changes/malformed modern rows are refused; stale house responses cannot downgrade the capability.
- **Offline:** v5 stores only complete confirmed modern state; pending/unconfirmed/malformed data cannot replace a good cache. v1-v4 remain readable and hydrate with unknown, read-only object state. No listening preference, audio handle or note history is saved.

Primary files: `backend/supabase/migrations/0027_object_state.sql`, `frontend/src/data/{objectContract,objectState,itemVersions,items,offline}.ts`, `frontend/src/game/objectDefinitions.ts`, and `frontend/scripts/catalog-objects.ts`.

## Verification and resource record

- **115 distinct targeted frontend tests passed across selected runs:** 38 new object/snapshot tests and 77 affected existing inventory/snapshot/session/Realtime tests. After fixes, only failed or affected/new subsets were repeated; no complete application suite was run.
- Typecheck, changed-file ESLint/Prettier, Python Ruff/format, generated catalogue/guide check and whitespace checks pass.
- Production/PWA build passes using the existing dotenv-free E2E config and disposable loopback public settings. Existing future-config-loader/large-chunk warnings remain; no unrelated build configuration changes. Precache: 100 entries / 3251.65 KiB.
- **One owned PostgreSQL 16 container at a time**, capped at one CPU and 384 MiB, without ports, Supabase, API, app server or browser. Fresh and populated-upgrade databases use local auth/storage stubs, not real JWT/PostgREST.
- Fresh schema and three SQL suites pass: new object security/state suite plus existing rotation and resale regressions. Upgrade preserves existing house/layout/catalogue prices/wallet, rejects/rolls back partial schema, preserves ON/revisions on replay and passes two-session switch/switch and switch/move contention.
- Unchanged successful SQL suites were preserved by input fingerprint during remaining upgrade checks. `--resume` refuses reuse if SQL inputs change. Early fixture failures involved disabled area expansion, existing direct-write guards, deferred test DDL and a missing test partner caused by session-role leakage; the fixture/harness was corrected. These are not claimed as new production defects.
- System Node 22.12 is below the repo engine requirement and prevented a jsdom worker from starting. The remaining Realtime tests passed with already-cached **Node 24.22.1**; no install/download or environment-wide replacement.
- Owned containers removed and the Docker Desktop started for this verification stopped. No hosted SQL, personal dotenv, paid service, browser, interactive preview or workflow change.

Evidence: [SQL receipt](issue-22/phase-2/results.json) and [client/check summary](issue-22/phase-2/validation.json). This is targeted Phase 2 verification, not the final full pre-PR gate or real-device acceptance.

## Reproduction and deployment boundary

After permission to use one temporary container, from the repo root:

```powershell
python backend/integration/object_state_check.py
# Only unfinished work after an unchanged successful fresh stage:
python backend/integration/object_state_check.py --resume
```

Client tests (use a Node version satisfying `frontend/package.json`):

```powershell
Push-Location frontend
node node_modules/vitest/vitest.mjs run tests/object-state.test.ts tests/object-snapshots.test.ts --maxWorkers=2
Pop-Location
```

The runner always removes its own container, including failure paths. It does not start/stop Docker Desktop itself. Its disposable role claims verify SQL/RLS/function boundaries; actual JWT/API, partner Realtime and browser touch acceptance remain for later authorised phases.

Migration **0027 has not been applied to hosted data**. Deploy the additive migration before using new object actions; then sync the generated catalogue capabilities. Existing servers keep the old compatible read/snapshot path. Do not roll back by dropping new columns while modern clients are using them; disable the object UI/redeploy the prior frontend and retain the additive schema until a reviewed recovery step.

## Review checkpoint and next phase

- [x] Secure shared power/media and independent revisions implemented.
- [x] Storage/transfer, conflicts, invalid writes, upgrade/replay and offline compatibility verified at the stated layers.
- [x] Read-only results preview generated from successful database results; resources stopped.
- [x] User approved this foundation and authorised Phase 3.

**Phase 3 is authorised:** wire all six lamps and fireplace into real room taps/accessible controls, apply approved effects/hints and show partner-visible state. Preserve seats, pets, Edit and walking. Temporary targeted Supabase/Realtime, owned test API/app and sequential Chromium/WebKit checks/screenshots are approved; stop everything afterward and keep the persistent preview off.
