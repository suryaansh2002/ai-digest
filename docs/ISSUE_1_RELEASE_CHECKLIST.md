# Issue #1: review and release checklist

This runbook is a preparation artifact. It does not authorize hosted SQL, a main
merge, client promotion or expansion enablement. Phase 4 verification results
belong in [the phase tracker](ISSUE_1_HOUSE_AREAS_PLAN.md).

## What is being released

One shared house receives four free starter rooms: living room, kitchen, bedroom
and bathroom. Starter-cottage limits are six total, living 1, kitchen 1, bedroom 3,
bathroom 2. Either partner can name rooms and buy permitted additions. Paid
additions increase independently per template/house: 200, 400, 600, 1,000, 1,600.
Free starters are excluded. Receipts, caps and debits are enforced atomically.

The client includes usable switching, naming and purchase confirmation. Furniture
is shared inventory, with placed items associated with a real room UUID. Each
device selects its own room. Pets remain in starter living-room slot 1; other
rooms use the existing default art. Per-room themes and richer navigation remain
follow-up #7; art #2, garden #9 and pet roaming #15 are separate. Additional
property purchases are tracked in #27. No new earning rules are introduced.

## Review before merging

- [ ] Suryaansh reviews the single `feature/1-house-areas` PR, including migration
      `0011_house_areas.sql`, RLS/grants, pricing and cross-issue boundaries.
- [ ] The six actual CI jobs pass on the reviewed implementation: frontend,
      backend, database, integration, browser Chromium and browser WebKit.
- [ ] Recheck migration allocation on the latest main. If 0011 has been consumed,
      renumber the migration and relevant contract references before final checks.
- [ ] Confirm a Supabase recovery point/export, responsible operator and the
      compatible frontend recovery build. Do not paste backups or credentials here.
- [ ] Coordinate Vercel's automatic main deployment. Hold promotion as necessary
      so a client requiring areas never reaches users before its schema exists.
- [ ] Check the physical iPhone items in [the device checklist](TESTING_DEVICE_CHECKLIST.md).
      Browser WebKit results do not constitute those results.

## Controlled rollout

```mermaid
flowchart TD
    Review[Reviewed PR and green CI] --> Hold[Hold frontend promotion if needed]
    Hold --> Schema[Apply complete additive migration in one transaction]
    Schema --> Off[Confirm expansion remains false]
    Off --> Client[Deploy area-aware client]
    Client --> Update[Update both partners, installed PWA and sleeping tabs]
    Update --> Verify[Verify live house, real room IDs and preserved layout]
    Verify --> Enable[Separately authorize and enable this house]
    Enable --> Smoke[Buy, retry, name, switch, decorate, reconnect and offline checks]
```

1. With separate release authorization, apply the complete reviewed migration in
   one transaction. Use the pinned migration CLI, or wrap the **entire** file in
   `BEGIN;` / `COMMIT;` for a reviewed SQL-editor operation. Never execute fragments.
2. Verify four free starter rooms, real same-house placement associations, wallet,
   item IDs/coordinates/flips, themes, pets/photos/membership and expansion false.
   Replaying the actual migration must not reset purchases or balances.
3. Promote the area-aware frontend. Core room functionality uses Supabase and
   does not require a FastAPI deployment for this issue.
4. Update both partners' installed PWAs and open tabs. Accept the update prompt,
   reopen, connect and verify **Rooms** appears with the expected layout. Bring
   sleeping/offline devices online and verify them too. Coordinate an explicit
   reload where needed; an arbitrary old binary cannot be forced to show a new UI.
5. Only with separate enablement approval, set the intended owned house's
   `area_expansion_enabled` to true as a trusted operator. Authenticated players
   cannot change it. Record the house and client build in the private release log.
6. Verify one 200-coin addition and receipt, exact-request recovery, naming,
   independent selection, furniture separation, shared coins, pet continuity,
   reconnection and offline cold start. Keep real spending/refunds reviewable.

Before enablement, the baseline client can place/move/flip/store in the living
room and use its themes. After enablement, its direct placement PATCH is rejected
with `area_client_update_required`; the current client uses `set_item_placement`.
The old UI may show a generic failed edit. This guard protects writes; it does
not make the old renderer area-aware. Coordinated client updates are mandatory.

## Recovery after rooms have been used

Keep the additive schema, paid rooms, receipts and item associations. Recover to
an **area-aware** frontend. Reverting to the original single-room bundle can draw
furniture from multiple rooms together and is not a supported recovery.

Do **not** set the house expansion flag back to false after paid/non-living data
exists to accommodate old clients: that would reopen the legacy-write window and
hide the new room navigation in the current client. Keep old writes rejected.
To stop further spending, a trusted operator can pause template availability
(`area_templates.purchasable=false`) instead. This affects every house using that
template and advances pricing versions; confirm its intended scope first.
Existing receipt lookup/exact retries remain available. Re-enabling requires
fresh quotes and confirmations; it does not alter existing receipts.

Do not drop areas, remove receipts, flatten placements, reset wallets or invent
refunds as part of a frontend rollback. Investigate wallet repairs separately.

## Evidence to record at release

- Reviewed commit, PR and all CI run links.
- Migration number/checksum, operator, time, recovery point and schema verification.
- Promoted client build and both partners' PWA/tab update checks.
- House enablement authorization/time and purchase/retry smoke receipt IDs.
- Actual physical-device outcomes and any unresolved limitations.

No hosted release or physical-device result has been recorded by Phase 4 tooling.

## If the client reaches people before the migration

Apply the migration first; that remains the plan. If the area-aware client is
promoted to production before it, it does not fail. A room row without any house
columns is recognised as an un-migrated database and the house opens in the same
read-only legacy view an old saved copy uses: live furniture, pets, photos and
coins are shown, editing and buying rooms are paused, and the banner says
"House update in progress · read only. Reload in a moment." Once the migration is
applied and the app is reloaded, rooms load normally. This only covers the gap;
it does not replace applying the migration before promotion.

## Sign-out ordering

Signing out shows a neutral loading state while the saved copy and the login are
removed, and shows the signed-out screen only once both are gone. A reload at any
moment after the signed-out screen appears therefore cannot bring the previous
person's room back (`tests/session.test.ts` and the offline browser journey cover it).
