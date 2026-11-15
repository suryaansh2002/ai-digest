# Issue #21: production implementation and acceptance

Branch: `feature/21-furniture-sit-sleep`. Base: main `a5f7ba8`.
The user approved Phase 2 and authorized completing Phases 3–7 together on
2026-11-12, including temporary services and the final local gate. This document
supersedes earlier pending art/phase approval notes. Keep one branch and one PR.

## What the player gets

```mermaid
flowchart LR
  A[Tap a usable seat or bed<br/>or choose Relax] --> B[Reserve a free reachable spot]
  B --> C[Walk to the marked spot]
  C --> D[Sit or sleep<br/>Partner sees the same pose]
  D --> E[Stand up or move away]
  B --> F[Cancel]
  C --> F
  E --> G[Release only your spot]
  F --> G
```

Both existing art styles and all eight looks are included. Six large pieces
have two places: Little sofa, Cream sofa, Rose/Grey cosy sofas and Blue/Olive
double beds. Other approved pieces have one. Of 84 current turn/flip views,
76 allow poses; eight quarter-turned armchair views stay unavailable because
their native art has no reviewed seated plane. Editing those views still works.
Tables, counters, baths, toilets and decor do not become seats.

## How the pieces fit together

```mermaid
flowchart TD
  A[Approved Phase 2 pixels] --> B[Reproducible compact atlas]
  B --> C[Avatar draws entry, held pose and exit]
  D[Explicit item and view rules] --> E[Stable A/B spots and outside approaches]
  E --> F[Controller owns one cancellable attempt]
  F --> C
  G[React Relax / Cancel / Stand up] --> F
  F <--> H[Temporary seat coordinator]
  H <--> I[Existing house Realtime channel]
  I <--> J[Partner's coordinator and avatar]
```

The avatar's walking position stays on a walkable tile beside the furniture.
Only its pose drawing moves onto the cushion or mattress. The sofa therefore
keeps blocking normal walking, normal move packets keep their existing shape,
and standing restores a safe floor position. A changed placement invalidates
the old pose. Missing pose art leaves normal walking available.

## Phases and milestones

| Phase | Implemented work | Checkpoint |
| --- | --- | --- |
| 1–2 | Audit, explicit eligibility decisions, eight-look/two-style poses and transitions, all-view gallery and actual Phaser proof | User approved; earlier evidence retained unchanged |
| 3 | Adopt pinned approved pixels into 296 cells; explicit catalogue capabilities; native view anchors, flips, stable A/B IDs and exterior approaches | Reproducible asset checks and all-view geometry regressions |
| 4 | Cancellable approach/reservation/arrival loop; pose has priority over idle/run; tap or accessible chooser, destination marker, Cancel/Stand up, safe exits and invalidation | Controller, UI and Avatar regressions; actual-app journeys |
| 5 | Cooperative one-holder-per-spot leases, one pose per account, late-join checkpoints, version/duplicate guards, bounded handoff reconciliation and expiry | Deterministic lost/reordered/stale message tests plus real two-person Realtime journeys |
| 6 | 240ms transitions, static reduced motion, labels, sleeping Zzz, foreground cushions/blankets, lifecycle cancellation, bounded presence and render resources | Sequential Chromium/WebKit phone-size checks, touch cycles and landscape/desktop screenshots; physical iPhone review remains separate |
| 7 | Guide/spec/licence/provenance updates; current-main check; local verification; cleanup; push and one review PR | Complete for review: [draft PR #104](https://github.com/suryaansh2002/pocket-home/pull/104); physical iPhone acceptance remains open |

## Coordination in simple terms

One connected device orders requests. A spot is reserved before walking and
becomes a held pose only after arrival. A second person can use a different
spot. Cancellation releases only the owning connection, visit and attempt.

```mermaid
sequenceDiagram
  participant A as You
  participant C as Current coordinator
  participant B as Partner
  A->>C: Request sofa spot A
  C-->>A: Reserve A
  C-->>B: A is reserved
  A->>A: Walk to approach
  A->>C: Arrived
  C-->>A: Confirm pose
  C-->>B: Show your seated pose
  A->>C: Stand up / cancel
  C-->>B: Release A
```

Requests use visit epochs, connection IDs, sequence numbers, placement
fingerprints, coordinator terms and state revisions. Old grants/cancels cannot
revive an old view or cancel a newer same-seat attempt. Reservations renew every
2s but approach is capped at 30s. Posed leases renew every 4s and expire after
12s without renewal. Request/arrival replies time out after 2.5s.

On membership change, new grants pause for up to 3s while peers report their
current settled hold. A presence checkpoint may lag, so the handoff uses a
direct confirmed-hold reply too. Duplicate writers disable new grants; a brief
partner reload overlap preserves the other unique account's settled pose.
Backgrounding, disconnecting or going offline clears your local pose; it is not
automatically restored on reconnect. Sit/stand transitions never request a Presence update; direct Broadcast
reconciliation is the source of truth for late joining. Other slow metadata
updates coalesce at most once/second. Interaction broadcasts remain
immediate. One session ticker and at most one pending presence timer are owned
and cleaned up by the channel.

These are cooperative client-side leases. There is no server lock, malicious
client protection or global exclusivity guarantee during arbitrary partitions.
No database rows, RPCs, snapshots, coins or rewards are added. New clients pause
furniture actions when a visible older client cannot participate. Ordinary
walking, decorating, pets and games continue using their existing contracts.

## Verification and findings

- Geometry covers all 84 views, independent spot capacity, mirroring, native
  alternate views, exterior approaches and placement fingerprints.
- Asset checks compare generated bytes against approved pinned input/output
  hashes, reject changed inputs and check complete bounded sequences for all
  eight identities. The 768×912 texture uses 2,801,664 base RGBA bytes before
  renderer overhead. No source pack is required for builds or packaging checks.
- Coordinator tests cover same-spot races, different spots, cancellation/grant
  reordering, old terms, handoff with lagging presence, reload overlap, legacy
  clients, duplicates, missing replies, lost cancels, silent leaders and expiry.
- Controller/session/UI/Avatar tests cover waiting versus arrival, late grants,
  blocked paths, stale controller ownership, furniture/visit changes, offline,
  snapshots, hidden pages, teardown, safe ordinary rendering and accessible
  actions. Teardown tests require zero remaining owned timers.
- Initial actual-app checks found presence bursts hitting the local Realtime
  client rate limit. The service permits only five Presence updates per client per 30 seconds,
  so a one-second throttle alone was insufficient. Sit/stand transitions now
  use only Broadcast; a 20-cycle regression requires zero Presence updates.
  Slow metadata updates additionally coalesce. See the official
  [limit explanation](https://supabase.com/kb/troubleshooting/realtime-client-presence-rate-limit-reached).
- Initial join checks also exposed stale checkpoint/duplicate reload windows;
  explicit reconciliation and membership-refresh guards address those cases.
- A benign HTTP metadata refresh now preserves the known current-room scope;
  it does not advertise a new connection state or eject a confirmed holder.
  Presence identifies the connected writer, while local readiness gates requests.
  Readiness and pose transitions do not request Presence writes.
- Existing browser assertions now expect the fourth Relax action and intentional
  sleeping after a bed tap. Resource samples wait for a completed scene update.
  Pet-ball sampling begins after Play is armed so HTTP/UI setup cannot consume
  the observation window before the throw. No production pet behaviour changes.
- Chooser requests dispatch after its dialog is removed from the DOM. Dispatching
  during the click handler violated the room's modal-cancellation contract; the
  regression observes DOM absence at the bus boundary. Late-join browser coverage
  fixes the acting player as the follower and waits for both devices' agreed
  membership before the journey, so remote grants are exercised consistently.
- Destination markers sort above the item's foreground, including pieces low
  in the room. A focused layer regression checks that ordering, resource reuse
  and destruction; a fixed absolute depth could hide the marker behind the item.
- The full gate found two existing E402 import errors in the wardrobe artwork
  test setup. Its path-based imports now use `importlib.import_module` after
  adding the script directory; the exercised artwork/test behaviour is unchanged.
- Full browser collection exposed missing Node ESM import attributes on the
  new generated JSON modules. Explicit JSON attributes fix those imports.
  Service-free `e2e:list` discovery now runs before expensive database stages,
  with a gate-order regression so import errors fail early. Discovery loads
  all 142 browser cases without starting any browser or server.
- Browser tests use disposable users/data and isolated app builds, forbid
  external browser origins, and check cleanup. Real iPhone hardware performance
  and the final subjective feel are **not** claimed by emulated WebKit tests.

Actual-app targeted checks pass for both partners sharing a sofa and mixed
styles sharing a purchased double bed, independent release and occupied-item
storage. Follow-up Chromium/WebKit checks pass for late join, leaving Room,
offline cancellation and eight repeated pointer/touch seat-to-floor cycles.
Those cycles have no growth in scene children, textures or texture frames after
warmup. Reduced motion and 44px Stand up fit landscape and desktop layouts.
The last affected journeys passed in both engines. Final verification is
recorded below; the user's remaining-only instruction was followed without
repeating successful suites.

[Chromium landscape](issue-21/production/chromium-landscape.png) and
[desktop](issue-21/production/chromium-desktop.png) previews are retained here.
Windows headless WebKit's page compositor omits the WebGL surface in these
resize screenshots. Direct snapshots from the actual WebGL renderer contain
71/75 sampled colours, with a live context and correct dimensions; this is not
accepted as physical iPhone display evidence. Browser capture now verifies
nonblank renderer pixels and saves separate native renderer PNGs plus interface
screenshots under ignored `frontend/test-results/issue-21-production/{engine}/`.
No bitmap replacement or test-only production renderer is used. The approved
Phase 2 visual receipts remain in `docs/issue-21/phase-2/`.

## Final verification and delivery

Code commit: `fb7c90f7a3c2add92d427429a49e92778b443d86`.
Delivery: [draft PR #104](https://github.com/suryaansh2002/pocket-home/pull/104),
same branch, targeting main `a5f7ba8`. Final tracker-only Markdown updates do not
change the verified runtime, artwork, tests, guide or tooling.

| Check | Result |
| --- | --- |
| Frontend regressions | 1,033 passed |
| Backend regressions | 237 passed |
| Artwork/exporter tests | 56 passed |
| Static checks, production build, catalogue/audio sync, SQL suites | Passed |
| Fresh database | 158 passed |
| Populated upgrades | 4 baseline + 1 areas + 1 rotation passed |
| Chromium | 71 journeys, 14 artwork and 6 audio checks passed |
| WebKit | 70 journeys passed in the full run; the remaining gallery case passed its isolated recheck; 14 artwork and 2 audio checks passed |
| Existing Windows WebKit audio limit | 4 PCM checks skipped; no new audio changes |

The full run reached stage 23 after its first 22 stages passed. One gallery
fixture failed before UI startup with `Framebuffer status: 0`; the other 70
WebKit journeys passed. Following the user's explicit instruction to continue
only remaining work, only that failed case was rechecked, then the two unstarted
WebKit artwork/audio stages ran. The isolated case passed. The original failure
receipt is retained; it is **not** rewritten as an uninterrupted green run.

Local evidence lives under ignored
`frontend/test-results/pre-pr/fb7c90f7a3c2-20261112T090648Z/`:
`report.json` retains the original run; `remaining/completion.json` records the
same-code completion, with the gallery recheck JSON/XML and remaining stage logs.
The PR describes this combined evidence and the browser/device limits.

All owned app/API/art/audio servers and containers were stopped. Docker Desktop,
started for this work, was stopped too. The interactive preview stayed off.
The CI workflow remains `disabled_manually`; no hosted data or workflow changed.

## Final review checklist

- [x] Approved artwork adopted without changing the eight existing identities.
- [x] Local controls, shared coordination and scoped cleanup implemented.
- [x] Targeted deterministic/unit tests added.
- [x] Targeted production journeys and available screenshot review complete; WebKit compositor/device limits documented.
- [x] All required local checks verified for the exact code commit; original failure and remaining-only completion retained.
- [x] Owned test services stopped; Docker Desktop stopped if started for this work.
- [x] Same branch pushed and one review PR opened: #104.
- [ ] Physical iPhone motion/performance and final visual acceptance by the user.

Keep the PR draft while physical-device acceptance remains open. Do not close
the issue or claim this last review was performed by automation.
