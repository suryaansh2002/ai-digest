# Issue #3 — Phase 5: controls, saved poses and interaction sounds

Date: 2026-11-04. Branch: `feature/3-furniture-rotation`.
The user authorized Phase 5 and sequential disposable verification services.
Phase 4 was already committed and pushed as `5e6cadf`.

## Player behavior

Only the two approved cosy sofas offer Rotate, and only in an enabled house.
Other furniture keeps its existing controls. A turn is free, retains the same
owned item ID and fixes the top-left tile. The live scene checks the new floor
space against edges, furniture, avatars and connected walking paths.

```mermaid
flowchart LR
    Pick["Choose stored furniture"] --> Draft["Preview: Rotate / Flip"]
    Draft --> Cancel["Cancel: keep saved pose"]
    Draft --> Place["Place: save the entire pose once"]
    Select["Select placed furniture"] --> Turn["Rotate at the same tile"]
    Turn --> Check["Does the new footprint fit?"]
    Check -->|Yes| Save["Save with the version you saw"]
    Check -->|No| Keep["Keep old pose and explain why"]
```

The Selected/Placing name chip, Flip, Store and Done remain. Busy/offline
mutation controls are disabled. A stored piece retains its saved direction and
flip when picked again; changes in a placement preview stay in a draft until
Place. Drafts and drag gestures remember their starting version, so they cannot
silently apply an old intention to a newer partner edit.

## Safe writes and partner updates

Current-schema clients send `set_item_placement_v2` with one absolute full pose
and `p_expected_version`. Saves for the same owned item are serialized; other
items can still be used. The writer checks scene geometry again immediately
before optimistic placement/rotation/movement.

```mermaid
sequenceDiagram
    participant A as Your app
    participant DB as Database
    participant B as Partner app
    A->>DB: Save target pose; expected version 4
    DB-->>A: Saved pose; version 5
    DB-->>B: Realtime pose; version 5
    B->>DB: Delayed edit; expected version 4
    DB-->>B: Conflict
    B->>DB: Read current inventory
    DB-->>B: Current pose; version 5
    Note over B,DB: Do not replay the delayed edit with version 5
```

- Optimistic rollback changes only the object still owned by that operation.
  An older response cannot replace newer Realtime state. Equal/older version
  echoes are ignored; an equal-version inventory refresh preserves a pending
  optimistic pose until acknowledgement.
- A save has a 12-second abort deadline; inventory page requests have 10-second
  deadlines. Failure, timeout or an invalid acknowledgement triggers an
  authenticated reread, without an automatic target retry or legacy fallback.
  An unconfirmed item stays locked if reconciliation fails, until a successful
  refresh. Invalid modern pose data leaves visible feedback and the last valid
  inventory intact.
- Room/account/view scope checks reject stale callbacks. An area change still
  reconciles the house inventory, but does not report the old action as a local
  success in the new view. Logout cannot restore the previous inventory.
- A complete room read with both furniture policy fields absent identifies a
  pre-0021 schema. Only that explicit legacy path uses the seven-argument RPC
  at angle zero. Present but invalid/missing modern fields never select legacy.
- Rotation availability and the sticky required contract remain separate.
  Contract 2 cannot become legacy/contract 1 through a delayed room read. A
  paused modern house can still move, flip, store and re-place existing angles;
  it cannot create a new turn. Core writes still go directly to Supabase.

## Offline copies

New snapshots use **v3**, carrying direction, flip, placement version and house
flags. Known v1/v2 copies normalize absent pose fields to zero without rewriting
the original saved copy during hydration. Modern malformed poses are rejected,
not converted to zero. Pending or unconfirmed writes cannot enter a snapshot.

The production offline journey verifies the exact pose after the debounced
snapshot write, cached native facings/audio and a read-only offline reload with
no mutation requests. Offline edits have no new queue.

## Sound ownership

The initiating action owns one cue. Async callers capture the audio scope and
an operation ID **before** waiting. Dismissing a sheet, leaving a game, changing
photo, changing room/account or leaving the scene invalidates stale sound work.
Successful actions may close their own sheet without cutting off their cue.

| Owner | Feedback |
| --- | --- |
| Edit controls / scene | Selection, draft changes, confirmed place/move/rotate/flip/store, visible rejection |
| Local navigation | Room change, panel change, inventory/Edit controls |
| Pets | Species-family opening, pat, confirmed feed/hatch, throw and a locally initiated ball catch |
| Shop | Confirmed purchase and wall/floor change; rejected requests |
| Photos / nudges | Confirmed post/download/nudge; accepted optimistic reaction; rejected requests |
| Memory Match | Accepted card/match/mismatch; one confirmed result/reward; neutral practice/queued completion |
| Tic-tac-toe | Confirmed move or win/draw/loss; no invented coin amount |
| Word Guess | Rejected submissions, confirmed move/result, explicit positive reward; letters stay quiet |
| Wallet | Visual gain animation only; balance refreshes and partner earnings make no sound |

Reward audit: quest rewards come from the post trigger; photo posting owns its
post confirmation. `submit_score` and `word_guess` expose `awarded`, so only a
positive amount selects the reward cue. `ttt_move` awards server-side but returns
no award amount, so its owner uses the actual game result. Capped games,
practice, queued scores and delayed queue flushes do not promise coin sounds.
Realtime handlers, redraws and reloads have no sound owner. This removes the
previous wallet/game double-chime path.

All twelve pet species/variants reuse the six adopted family clips. A ball-catch
callback belongs only to a local throw and retains its audio scope; remote or
autonomous pet motion stays quiet. The current ball has no bounce event, so the
audition's bounce option is not presented as implemented gameplay. Continuous
dragging, individual letters and blocked walking remain quiet. Optional local
footsteps retain Phase 4's distance and lifecycle gates.

## Verification and checkpoints

**M5 complete locally.** Implementation, automated checks, visual proof and
owned-resource cleanup are complete. Stop for review before Phase 6.

| Check | Result |
| --- | --- |
| Frontend unit/component regressions | **857 passed / 90 files**, two workers maximum |
| Frontend lint / TypeScript / formatting | Pass; format gate includes the touched gameplay/data modules |
| Generated catalogue / audio | 163 catalogue rows and guide tables; 35 original clips / 520,928 bytes verified without writing |
| Production build / PWA | Pass; 90 precache entries; existing large-chunk advisory remains |
| Browser control fixture checks | 13 backend tests, Ruff check and formatting pass |
| Chromium | **5 passed**, zero skipped/flaky/unexpected; final run 73.8 seconds |
| WebKit | **5 passed**, zero skipped/flaky/unexpected; final run 146.6 seconds |
| Visual proof | Production offline screenshots below inspected; native side view and disabled Edit render correctly |
| Services | Disposable accounts/rows/uploads cleaned; owned app/API/browser services and stacks stopped; no containers left; owned Docker Desktop stopped |

Final browser commands (run sequentially, one owned stack/engine at a time):

```sh
npm run e2e -- --project=chromium furniture-rotation room-art.spec.ts room-art-offline.spec.ts upgrade.spec.ts
npm run e2e -- --project=webkit furniture-rotation room-art.spec.ts room-art-offline.spec.ts upgrade.spec.ts
```

Local logs are ignored under `frontend/test-results/issue3-phase5-*`. Final
reports record Chromium's five passes in `issue3-phase5-chromium-verified.log`
and WebKit's five passes in `issue3-phase5-webkit-verified.log`. No test is
silenced or marked expected-failure to obtain these results. Initial failures
exposed an insufficient snapshot wait and the obsolete direct-PATCH expectation;
both assertions were corrected to verify the actual contract. WebKit also
exposed offline live/queued metadata reads: cached-session startup now uses the
matching saved copy immediately and queued area sync checks connectivity.
Regression tests prove the offline and cross-account boundaries. Delayed
rename/photo responses also cannot downgrade the sticky furniture contract.

![Chromium: saved native side-view sofa, read-only offline house](issue-3/phase-5-offline-chromium.png)

![WebKit: saved native side-view sofa, read-only offline house](issue-3/phase-5-offline-webkit.png)

These are browser emulations, not physical phone checks. They verify caller
requests, persistence, cached assets and rendering; no speaker/headphone result
or new native PCM measurement is claimed. Cue playback still obeys gesture,
mute, foreground, cooldown and resource limits.

No SQL, catalogue seed, artwork exporter or production backend behavior changed
in this phase, so their complete earlier suites were not rerun unnecessarily.
The prior database/art results remain historical Phase 2/4 evidence, rather
than newly claimed Phase 5 passes.

New tests cover versioned requests, item-level busy controls, draft commit/cancel,
stale draft rejection, invalid modern reads/snapshots, paused rollout, older
Realtime/HTTP responses, account/area changes, hanging/uncertain saves and safe
reconciliation. Audio-owner regressions cover all three registered games,
reward caps, neutral practice/queued results, silent wallet updates, sheet
dismissal and pet-family clips. Existing furniture-art and actual pinned-client
PWA upgrade journeys are also run against this schema.

The old-client test keeps the recorded bundle at
`1ab17978bf76e6e0899cd1a099fdc90b9d5a02cc`. Migration 0021 intentionally revokes
its direct item PATCH permission **before** room expansion or rotation
enablement. The updated test requires HTTP 403 / SQLSTATE 42501, checks the
unchanged server pose, exercises edits through the current client, and retains
the real v1 saved-copy/PWA upgrade checks. It does not restore old grants or
modify the frozen client. The seven-argument RPC compatibility path is a
different, newer legacy client contract.

## Next checkpoint

**Phase 6** is the complete regression and listening acceptance pass: the full
rotation/old-client/PWA matrix, cross-action races, native audio/browser/device
behavior and visual/touch checks. Record actual iPhone/speaker/headphone outcomes
separately from automated browser assertions. The installed Windows WebKit audio
API gap remains in [Phase 3 evidence](ISSUE_3_PHASE_3_AUDIO.md).

No new artwork, economy, migration or hosted activation is part of Phase 5.
Cross-player geometry races remain outside this issue's SQL contract. Rotation
is enabled only inside the disposable test fixture; hosted defaults remain off.
Phase 7 remains one PR and the separately authorized release handoff.


Upstream note: fetching origin during verification found `origin/main` at
`8890368` (PR #57): hosted CI is disabled and `scripts/pre-pr.sh` is the required
full local gate before a PR. The feature branch had no remote changes to pull.
The upcoming acceptance/handoff must integrate that main change, preserve this
issue's audio/browser checks, and record the full local gate on the actual PR
head. No hosted CI pass is claimed here. The upstream runner's Unix venv paths
also need to be accounted for on Windows without changing the approved process
limits or silently skipping Docker suites.
