# Issue #22: final handoff and release checks

## PR integration: 14 November 2026

User authorised resolving [draft PR #126](https://github.com/suryaansh2002/pocket-home/pull/126).
Merged main `bdffd50` (welcome-home work) into the issue branch. The only
conflict was `docs/RELEASE_NOTES.md`: both the unreleased shared-object notes
and main's Edit/bed/welcome release notes are retained. Runtime files merged
without manual edits.

150 targeted unit/component tests across 13 files pass, covering arrival,
greetings/waves, avatar/pet behavior, room controls, objects/listening/audio and
furniture. TypeScript, ESLint, format and diff checks pass. Room-view tests
emit React act warnings. No database/browser services were started and no full
gate was rerun. The earlier full/selected Phase 6 evidence belongs to `f913c21`;
it must not be presented as full verification of this newer combined head.
The PR body records the integration commit. Physical-device acceptance and
intermittent-browser review remain open; retain draft status.

The following preparation notes describe the original pre-gate checkpoint.

Branch: `feature/22-shared-object-interactions`. Phase 5 is approved and pushed
as **`84a0c52`**. The user authorised Phase 6 and its temporary full local checks;
PR publication and hosted deployment have not been requested. Keep one branch
and eventual PR. `origin/main` **`c28a7f7`** is already an ancestor of this branch;
the current-main review requires no additional merge.

[Implementation tracker](ISSUE_22_INTERACTIVE_OBJECTS_PLAN.md) ·
[All-eight-look and offline review gallery](issue-22/phase-5/index.html) ·
[Sound/channel review](issue-22/phase-4/index.html)

## What this branch delivers

- Six existing lamps and the brick fireplace have saved, shared ON/OFF state,
  reviewed local glows/flames, nearby hints and accessible controls.
- Walnut TV costs 120 coins and has three saved channels. Oak record player
  costs 90 coins and has three saved tracks. Little upright piano costs 160 coins
  and offers short local notes. Front and horizontal flip use approved original
  drawings; no invented sideways views or new character animation is claimed.
- Shared power/selection never implies local listening. Listen here is explicit;
  Stop listening leaves shared power alone. Closing Interact keeps music playing.
  Room/account/background/mute exits revoke consent. Delayed replies/decodes and
  uncertain saves cannot restart obsolete listening.
- Additive migration 0027 protects power/media writes and independent state
  revisions. Storage/room transfer atomically switch an object OFF while keeping
  its selection. Client merges retain newer placement and newer object state.
- Confirmed v5 copies preserve choices offline, with writes/listening disabled.
  v1-v4 readers keep unknown object state distinct from confirmed OFF.

No earning rules, house limits, existing item prices, new room prices, rewards,
push behavior, production FastAPI endpoint or hosted workflow is changed.

```mermaid
flowchart LR
  Source[One clean committed branch] --> Gate[Full local gate]
  Gate --> Review[Code and physical phone review]
  Review --> DB[Apply migration 0027 atomically]
  DB --> Seed[Apply generated catalogue]
  Seed --> App[Deploy reviewed frontend and update clients]
```

## Automated acceptance and its evidence

This document is committed **before** running the gate so verification has an
exact, clean SHA. It does not predeclare a passing run. The final handoff records
the tested SHA, actual counts, failures/rechecks and receipt location. Check the
receipt rather than treating this pre-run document as a test result.

From the repo root, with an approved temporary-service window:

```powershell
backend/.venv/Scripts/python.exe scripts/pre_pr.py
# Reuse already-passed stages only on the same commit:
backend/.venv/Scripts/python.exe scripts/pre_pr.py --resume
```

Use the Node version required by `frontend/package.json` (the available cached
24.22.1 works); no dependency upgrade is required. The runner pins an existing
art interpreter through `POCKET_ART_PYTHON`, caps unit workers at two and runs
database/browser groups sequentially. Interactive preview stays off.

The full gate includes all static checks, frontend/backend coverage, artwork
tests, every SQL suite, fresh Supabase, four existing upgrade rehearsals, the
object-state populated upgrade/races, and each engine's complete app/art/audio
journeys. The added `objects:check` reproduces the original runtime sheet/WAVs
byte for byte. Object-state evidence goes under ignored test-results, preserving
Phase 2's committed historical receipt. The production build uses `envDir:false`
and explicit public loopback settings, not personal dotenv files.

The ignored receipt is under
`frontend/test-results/pre-pr/<sha12>-<timestamp>/report.json`. A successful full
run has `mode: full`, `full: true`, `passed: true`, the tested SHA and every
required stage. A failed first attempt stays visible. If a later-stage failure
needs a selected follow-up, retain the original and record precisely what was
reused/rechecked; never describe combined evidence as uninterrupted first-green.
The final local review summary is written to
`frontend/test-results/issue-22-phase-6/acceptance.json` after verification.

Phase 5's 90 selected frontend, 15 fixture and 26 distinct browser passes remain
in its versioned evidence. Its measured one canvas, 36 textures, 1765 frames,
230 scene objects, bounded subscriptions and sub-2MiB decoded cache are desktop
counts, not proof of physical iPhone heap use or FPS.

## Deployment order — not performed by this task

1. Review the code/device results and take the normal database backup. Confirm
   the deployed schema includes migration 0026; 0027 deliberately rejects a
   partial object schema instead of silently completing an unknown deployment.
2. Apply `backend/supabase/migrations/0027_object_state.sql` in one transaction.
   Keep existing layout, membership, wallet and catalogue prices intact.
3. Apply the generated `backend/supabase/seed_catalog.sql` from this reviewed
   commit. It includes 167 rows, the three new item prices and validated object
   action/media capabilities. `catalog:check` must agree before applying it.
4. Deploy the frontend including the object sheet and six WAVs. No production
   FastAPI deployment or new service secret is required for object use.
5. Update both clients before buying the new furniture, then verify partner
   power/selection, no remote autoplay, seated use, reload and a saved offline copy.

Older clients can be read-compatible with previously known inventory, but a
bundle without these three catalogue keys is not a supported rollback once they
are owned. The real legacy-client test does not promise old software can render
new item types. Keep the reviewed catalogue and snapshot readers during recovery.

## Recovery

Prefer a forward frontend correction retaining the new catalogue/readers and
additive schema. If writes must be paused, a reviewed maintenance operation can
disable purchases of the three new catalogue keys and revoke authenticated
execution of `set_item_state(uuid,uuid,boolean,text,integer,integer)`. Existing
shared state remains readable; local Stop listening still works. Restore only
the reviewed grants/capabilities after the fix. This task performs none of those
hosted operations.

Do not drop state columns/functions or delete owned furniture as a routine
rollback. Do not clear a good saved copy to hide an error. Reconcile canonical
state after an uncertain save instead of repeating the mutation automatically.

## Physical iPhone/PWA acceptance — still open

- [ ] Two actual devices agree on lamp/fireplace power and TV/player choices.
- [ ] Turn on alone stays silent; Listen here is audible at the preferred volume.
  Close Interact and walk while listening. Stop, mute/zero volume, hide/switch
  apps, interrupt with a call, change rooms and return: no surprise restart.
- [ ] Seated/standing avatars in both families keep correct depth beside objects;
  native flips, flames, channels and note feedback look right with reduced motion.
- [ ] Phone portrait/landscape controls and safe areas fit; pet throw, floor
  movement and Edit remain reliable with the new objects placed.
- [ ] Installed PWA reopens saved media read only offline, updates cleanly and
  reconnects without autoplay; repeat interaction/navigation without a slowdown.

Windows WebKit here lacks native realtime/offline Web Audio. Its functional and
visual results do not count as iPhone listening acceptance. Native Chromium PCM
results and the original music provenance remain recorded separately.

## Review boundary

All six implementation phases are prepared for review; automated acceptance is
determined by the exact receipt and final handoff, not checked in advance here.
Physical device acceptance, the other developer's review, PR publication and
hosted release are separate checkpoints. Keep the eventual PR draft while the
device review is outstanding. Do not close issue #22 or merge automatically.
