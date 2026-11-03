# Issue #1, Phase 3: room client and compatibility

Implementation checkpoint on `feature/1-house-areas`. No hosted migration or
expansion enablement has been performed. Phase 4 remains the acceptance/review
checkpoint; the interactive local preview remains deferred by the user.

## How the client fits together

```mermaid
flowchart TD
    Session[Signed-in house and member] --> Areas[Load all rooms and assigned policy]
    Areas --> Ready[Live, complete house context]
    Ready --> Picker[Room list, rename and local selection]
    Ready --> Quote[Ask database for a price]
    Quote --> Confirm[Show exact price and request confirmation]
    Confirm --> Persist[Save purchase UUID and original intent on device]
    Persist --> Buy[Atomic buy_area RPC]
    Buy --> Receipt[Verify receipt and refresh rooms and wallet]
    Buy --> Unknown[Interrupted response: retain pending request]
    Unknown --> Read[Read receipt or explicitly retry identical request]
    Picker --> Scene[One scene with room-specific furniture and collision]
    Picker --> Presence[Same house channel, room ID and visit epoch]
    Areas --> Cache[Complete version 2 offline snapshot]
```

`areas.ts` owns metadata and the local room selection. Reads use a cursor rather
than assuming every house has four or six rooms. The assigned policy validates
starter slots, template caps and total capacity before mutations become available.
Refreshes preserve a selection made while their requests were in flight.

`readiness.ts` centralizes write availability. A network connection alone is
insufficient: the signed-in user, live house and complete area context must match.
Editing, purchases, pets, photo posting/reactions and profile saves respect this
boundary. Context checks discard responses belonging to a previous login.

## Purchase recovery

The UI asks for a fresh quote and explicitly confirms its amount. Editing a name
or template invalidates confirmation. A definitive rejection requires another
quote; the client never silently accepts a higher price.

Before sending a purchase, the client persists its UUID, actor, house, name,
template, price, ordinal and policy/pricing versions. A timeout or upstream error
retains that exact request. While it is unresolved, new purchases are blocked.
Reconnecting reads the receipt; absence alone does not prove failure. The explicit
retry sends the original request, whose database idempotency prevents a second
charge. Storage failure blocks dispatch. A late result cannot delete a newer
pending request. Pending intents are account/house scoped and survive sign-out
for safe recovery when the original account returns.

Authentication, rate-limit and gateway errors on a retry retain the pending
intent too: they cannot prove that the original transaction failed. Only a
recognized definitive business rejection clears it. Regression tests first
demonstrated the unsafe clearing on 401/403/429, then passed with this boundary.

## Scene, partner and pets

The house inventory remains shared. One selector filters placed furniture by
room ID for rendering, collision, hit testing and placement. Stored furniture
has no room association until placed through `set_item_placement`.

Switching rooms clears editing/dragging, paths and remote avatar targets without
recreating the game. Each device retains its own selected room. Presence and
movement include a room ID and a fresh visit epoch; stale packets from an earlier
visit cannot reposition an avatar. Partners remain online across the house but
their avatars appear only when both visit the same room.

Realtime metadata reads coalesce bursts and repeat if another change arrives
while a read is running. A regression first demonstrated the missed second
change and then passed with this repeat-read behaviour.

Pets remain in starter living-room slot 1. Their simulation uses the living-room
collision grid even when the host visits a bedroom. Sprites and hit testing are
hidden elsewhere; the simulation and broadcasts continue. Per-room themes and
pet roaming are deferred to their separate issues; the living room retains its
existing wall/floor keys and other rooms use the existing default shell.

## Offline and rollout boundary

- Version 1 snapshots retain the original furniture layout as an explicitly
  read-only living-room view. No area UUID is invented. Only live metadata can
  replace this adapter.
- Version 2 snapshots contain the complete room list, policy, rules, templates,
  inventory associations and selected room. Invalid ownership, missing starters
  or incompatible metadata reject the cache. Offline navigation is local and all
  mutations remain disabled until live loading succeeds.
- Snapshot writes are serialized. Sign-out clears the saved house and prevents
  an earlier queued write from restoring it afterward.
- `area_expansion_enabled` remains false by default. The new client uses the
  placement RPC in both rollout states. Once enabled, the existing database gate
  rejects direct legacy placement updates with `area_client_update_required`;
  legacy movement without room IDs is accepted only before enablement.

Phase 4 must still exercise the actual old production/PWA bundle across this
boundary, prepare release/recovery instructions and confirm the operator's
enablement decision. Do not enable a hosted house based on this document.

## Verification record

The new browser fixtures are confined to each run's disposable house. Expansion
fixtures enable only that house. The pagination fixture assigns a new synthetic
policy with 104 starter rooms; it never edits published cottage rules. Vite's
optimizer cache resides in the disposable source copy, outside the shared
dependency junction, avoiding Windows file locks between runs.

Final results and cleanup evidence are recorded at the Phase 3 checkpoint in
[the main plan](ISSUE_1_HOUSE_AREAS_PLAN.md). Chromium and WebKit results are browser
checks, not physical iPhone certification. No issue PR, CI or deployment is
claimed at this checkpoint.
