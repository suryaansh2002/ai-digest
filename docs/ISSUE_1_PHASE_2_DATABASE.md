# Issue #1, Phase 2: database and purchase contracts

This is the database foundation on `feature/1-house-areas`, not the Phase 3 UI.
The user approved Phase 2, temporary database tests, a 200-coin base and
Fibonacci-style growth on 2026-11-01. The local app preview remains off until
the implementation phases are complete and its launch is approved separately.

## Schema

`0011_house_areas.sql` adds five tables:

| Table              | Purpose                                                                                       |
| ------------------ | --------------------------------------------------------------------------------------------- |
| `area_templates`   | Stable room templates, display labels, base price, availability and automatic pricing version |
| `house_types`      | Versioned house layouts, total cap and permanent publication timestamp                        |
| `house_type_rooms` | Allowed templates, starter counts and template caps for a type/version                        |
| `areas`            | Actual owned rooms, custom names and numbered free-starter slots                              |
| `area_purchases`   | Immutable, house-private purchase receipts and retry identities                               |

The existing `rooms` row remains the shared house/wallet and gains type key,
type version and `area_expansion_enabled` (default **false**). Existing membership,
pairing and wallet/reward RPC signatures remain unchanged. No second property
is implemented; that is [#27](https://github.com/suryaansh2002/pocket-home/issues/27).

The starter cottage has four free rooms, six total spaces, and maxima living 1,
kitchen 1, bedroom 3, bathroom 2. Starters count toward capacity. Purchased rooms
have `starter_slot = NULL`; free ones use positive numbered slots. A larger type
can supply two starter bedrooms without duplicate identity or extra receipts.

Once assigned, a type's `published_at` makes it and its rules immutable, even if
its final house is later removed/reassigned. New rules require a new version.
Before assignment, validate total starter count and at least one living room.
Deferred integrity checks ensure all expected starter slots exist and every
paid area has exactly one matching receipt at commit.

`items.area_id` is nullable: placed means one area, stored means NULL. A composite
foreign key binds area and item to the same house. Furniture identity, coordinates
and flipped state survive upgrade. The house owns inventory across all its rooms.
Grid geometry remains the existing client-side validation follow-up.

## Pricing and transactions

Paid ordinal 1, 2, 3, 4, 5 costs **200, 400, 600, 1,000, 1,600**. Free starters
do not advance the ordinal. A template's purchases in another house or a rename
cannot change this house's progression. Use integer coins with overflow rejection.
Both caps still apply, so a starter cottage cannot buy a fourth bedroom.

The purchase locks its house before reading capacity/history or spending. It
then locks the template consistently and recalculates the accepted quote.
Wallet debit, room creation and receipt insertion share one transaction.
Existing item/egg spends and photo rewards serialize on the same house row.

The client generates a request UUID **once** before dispatch and persists it with
the original normalized intent. An exact successful retry returns its original
receipt before checking current limits, pricing or the rollout switch. Changing
the actor or intent under the same UUID fails. A new intent needs a new request
only after any uncertain earlier result is reconciled.

Room names are trimmed, 1–40 Unicode code points, and reject control characters.
Duplicate names are allowed. Clients should use code-point counting, not JavaScript
UTF-16 string length, so server/client validation agrees for emoji.

## Authenticated RPCs

All new public RPCs require a current member. Anonymous/outsider calls cannot
retrieve house data or mutate it. Internal pricing, provisioning and integrity
helpers have no client execution grant and use a trusted search path.

### Quote: `get_area_quote(p_room, p_template)`

Returns house/type identity, current wallet, total/template owned counts and caps,
pricing version, paid ordinal, price, affordability and status. A quote reserves
neither money nor capacity. At a cap or disabled template, no purchasable price
is returned. Missing template rules mean unavailable, never unlimited.

### Purchase: `buy_area(...)`

Send these names through `supabase.rpc`:

```json
{
  "p_room": "house UUID",
  "p_template": "bedroom",
  "p_name": "Guest room",
  "p_request_id": "one persisted request UUID",
  "p_expected_price": 200,
  "p_expected_ordinal": 1,
  "p_pricing_version": 1,
  "p_house_type_key": "starter_cottage",
  "p_house_type_version": 1
}
```

Use versions/price from the actual quote; the example is not a durable quote.
Expected price is a comparison guard, never an authority to charge.
Success returns the immutable `area_purchases` row including the new `area_id`.
Both partners can read their house's receipts for reconciliation. Members cannot
insert/update/delete receipts or directly insert/delete areas.

### Placement: `set_item_placement(...)`

Accepts `p_room`, `p_item`, `p_area`, `p_is_placed`, `p_tile_x`, `p_tile_y`,
`p_flipped`. Send the complete placement state with a real same-house area UUID;
storing uses `p_area = NULL` and `p_is_placed = false`. Returns the same item row.
The function verifies membership, item ownership and placement association.

Before expansion is enabled, legacy item PATCH still defaults new placements to
the starter living room, retains existing areas and clears them on storage.
Non-living placement is blocked in this window. Once enabled, direct client item
PATCH raises `area_client_update_required`; the restricted placement RPC remains
available. This database guard prevents old clients silently saving wrong-area
edits. It does not force an old renderer to reload or render new rooms correctly.

Members can rename areas with name-only PATCH and membership RLS. They cannot
change template, starter identity, policy assignment, wallet or rollout switch.

## Error contract

PostgREST reports raised business exceptions as unsuccessful RPC responses;
inspect the exact message rather than treating every error as insufficient funds.

| Message/status                                                             | Client response                                                 |
| -------------------------------------------------------------------------- | --------------------------------------------------------------- |
| `area_expansion_not_enabled`                                               | Keep multiroom controls unavailable                             |
| `house_full` / `area_template_limit`                                       | Refresh capacity and explain the limit                          |
| `area_template_unavailable`                                                | Refresh available template choices                              |
| `area_quote_changed`                                                       | Fetch a fresh quote and require confirmation                    |
| `not enough coins`                                                         | Refresh shared balance                                          |
| `area_request_conflict`                                                    | Resolve the persisted original request; do not blindly resubmit |
| `invalid_area_purchase`                                                    | Check request ID/name and required intent                       |
| `area_price_overflow`                                                      | Do not purchase; report unavailable pricing                     |
| `area_client_update_required`                                              | Require the supported client before editing                     |
| `invalid_item_area` / `stored_item_has_area` / `placed_item_requires_area` | Refresh item/area context; reject the invalid mutation          |
| `not a member`                                                             | Resolve the authenticated house session                         |

## Upgrade, replay and release

The migration creates missing starters once and backfills only placed items
without an area into their starter living room. It preserves names, IDs, valid
placements, purchased rooms/receipts, price configuration and assigned policy
versions on actual SQL replay. The final validation also checks pre-existing
rows even if replay inserts nothing.

Apply **the complete file in one transaction**. The pinned CLI and scratch runner
provide this boundary. For a reviewed manual SQL-editor deployment, wrap the
complete migration in `BEGIN;` / `COMMIT;` and execute it together; do not select
individual fragments. Hosted SQL has not been applied by this work.

Keep expansion false until Phase 3's client and upgrade/readiness checks pass.
Coordinate schema before client rollout, considering Vercel's automatic main
deployment. After non-living data exists, recovery needs an area-aware client;
never drop paid rooms or receipts to recover from a frontend failure.

## Verification and resource limits

Fresh-schema tests: `integration/test_house_areas.py` plus the original integration
suites. Populated-upgrade tests: `integration/test_house_areas_upgrade.py` applies
the actual file after an injected failure and replays it after edits/purchases.
Scratch SQL adds `house_areas_test.sql` alongside the existing five suites.

For this user's resource preference, run the groups sequentially so no more than
one Supabase stack (five containers) is live, followed by scratch Postgres:

```sh
python -m pytest -c pytest-integration.ini --ignore=integration/test_house_upgrade_baseline.py --ignore=integration/test_house_areas_upgrade.py -s --junitxml=test-results/phase2-integration.xml
python -m pytest -c pytest-integration.ini integration/test_house_areas_upgrade.py integration/test_house_upgrade_baseline.py -s --junitxml=test-results/phase2-upgrades.xml
```

Then `npm run test:db` from frontend. Normal full CI discovery includes everything;
the split is a local resource limit. Results belong in the main phase tracker.
