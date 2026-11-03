# Issue #1: house types, capped expansion and delivery plan

| Field             | Value                                                                                  |
| ----------------- | -------------------------------------------------------------------------------------- |
| Issue             | [#1: house and area foundation](https://github.com/suryaansh2002/pocket-home/issues/1) |
| Owner / reviewer  | Aishwarya / Suryaansh                                                                  |
| Branch            | `feature/1-house-areas`                                                                |
| Base              | Updated `main` at `1ab17978bf76e6e0899cd1a099fdc90b9d5a02cc`                           |
| Created / revised | 2026-11-01, Asia/Singapore                                                             |
| Status            | Phase 4 local acceptance complete; draft PR/CI delivery                                |
| Delivery          | One issue branch and eventual PR, with reviewable phase commits                        |

This document is the design and progress record. The user's revised requirements
replace the original proposal of six free areas and one area per kind. The new
design starts each house with four rooms and allows paid expansion, including
multiple rooms of the same template. Prices rise separately for each template.
This revision replaces unlimited expansion with house-type rules: each house
has both a total room cap and per-template caps. Additional property purchases
are a separate future feature, not part of this implementation.

Phase 1 evidence and future implementation contracts are in
[ISSUE_1_PHASE_1_CONTRACTS.md](ISSUE_1_PHASE_1_CONTRACTS.md).

These phases are separate from the original product phases and the completed
testing programme. Update decisions, checklists and actual results as work proceeds.
Do not mark a proposed choice as approved or an unperformed check as passed.

## 1. The product in simple terms

### Start with four free rooms

A new house receives one living room, one kitchen, one bedroom and one bathroom.
This happens once when the house is created, not every time someone logs in or
when their partner joins. Existing houses receive the same starter set for free.

```mermaid
flowchart TD
    H["One shared house"] --> L["Living room: free starter"]
    H --> K["Kitchen: free starter"]
    H --> B["Bedroom: free starter"]
    H --> BA["Bathroom: free starter"]
    H --> W["One shared wallet and inventory"]
```

There is no study or garden in the initial set. Those can become additional
purchasable templates in their own work, when their presentation is ready.

### Expand within the limits of your house type

Everyone initially receives the same starter house type, provisionally called
"Starter cottage". The house type describes its starter rooms and expansion
limits. A house is the actual property owned by the couple.

Two limits apply together:

1. **Total cap:** how many rooms the whole house may contain.
2. **Template cap:** how many living rooms, kitchens, bedrooms or bathrooms it may contain.

Starter rooms count toward both caps. Renaming a room does not change its
template or free a slot. Repeated templates are allowed only within these rules.

**Starter-cottage limits accepted at the 2026-11-01 design checkpoint:**

| Starter cottage rule | Free starters | Maximum owned |
| -------------------- | ------------- | ------------- |
| Living room          | 1             | 1             |
| Kitchen              | 1             | 1             |
| Bedroom              | 1             | 3             |
| Bathroom             | 1             | 2             |
| Whole house          | 4             | 6 total       |

For example, adding two bedrooms fills the six-room cottage. Alternatively, the
couple could add one bedroom and one bathroom. The individual caps do not promise
that every template can reach its maximum simultaneously: the total cap still applies.

```mermaid
flowchart TD
    H["Starter cottage: at most 6 rooms"] --> S["Four free starter rooms"]
    H --> X["Two expansion spaces in this example"]
    X --> A["Option A: bedroom + bedroom"]
    X --> B["Option B: bedroom + bathroom"]
```

Either partner may buy an allowed extra room with shared coins. The database
enforces the caps, even if both partners buy simultaneously. At a limit, no coins
are taken and the app explains whether the house is full or that template is full.

Buying a room does not buy starter furniture again or create a new wallet,
membership, pet, photo feed or reward. No new earning rules are part of this change.

### Future: different houses with different rules

Later, couples may purchase additional properties with other starter layouts
and expansion limits. Owning a larger house is distinct from adding a room to
the current house; no house-type upgrade, marketplace or second-house ownership
is implemented in issue #1.

```mermaid
flowchart TD
    C["The couple"] --> S["Starter cottage: owned from the start"]
    C -.-> L["Future: purchase a larger house"]
    C -.-> O["Future: purchase another house style"]
    S --> SR["Its starter rooms and caps"]
    L --> LR["Its own starter rooms and larger caps"]
    O --> OR["Its own layout and caps"]
```

Track that property progression in [issue #27](https://github.com/suryaansh2002/pocket-home/issues/27). Implement type
configuration and explicit house-scoped APIs now so room purchasing does not
hard-code starter-cottage limits. Do not build speculative multi-property UI now.

### Separate template from display name

A template describes the underlying room type. A display name is whatever the
couple wants to call that particular room, within normal text limits.

| Room ID | Template | Display name    |
| ------- | -------- | --------------- |
| A       | bedroom  | Our bedroom     |
| B       | bedroom  | Guest room      |
| C       | bedroom  | Reading nook    |
| D       | kitchen  | Midnight snacks |

Renaming a bedroom to "Kitchen" does not turn it into the kitchen template or
change its price history. Names may repeat; IDs identify rooms. A template is
immutable after creation in this proposal. Changing a room's template, selling,
demolishing, refunding, gifting and moving rooms between houses are out of scope.

### Each template gets more expensive independently

The user approved a 200-coin base and Fibonacci-style growth on 2026-11-01.
Each template has a separate lifetime paid-purchase count within its house.

```text
Paid additions: 200, 400, 600, 1,000, 1,600, 2,600, ...
Each amount after the first two is the sum of the previous two.
```

Free starter rooms do not count as purchases. Renaming a room does not change
its template or pricing history. A room must satisfy both caps before it can be
bought, regardless of wallet balance.

| Bedroom instance in the starter cottage | Price                               |
| --------------------------------------- | ----------------------------------- |
| First, supplied with the house          | Free                                |
| Second                                  | 200 coins                           |
| Third                                   | 400 coins                           |
| Fourth                                  | Unavailable: bedroom limit is three |

Larger synthetic policies test later paid ordinals, including 600 and 1,000.
The database checks integer overflow and never wraps a price. Base-price or
availability edits automatically advance the pricing version; receipts retain
their actual charged price and original parameters. Existing rewards and
furniture prices remain unchanged. Expansion remains off pending Phase 4's
compatibility/release acceptance; only owned disposable fixtures have enabled it.

## 2. Scope and current implementation

The current source has one physical `rooms` row per couple. It holds identity,
invite code, timezone, coins, streak and living-room theme. `room_members` and
existing RPCs enforce the current two-person household. `items.room_id` is item
ownership; placement has coordinates and flipped state but no area reference.

`create_room` creates the house and starter furniture. `buy_item` and `buy_egg`
conditionally update the shared wallet and create inventory. The frontend keeps
whole-house inventory, renders all placed furniture and uses one house Realtime
channel. Presence and movement currently have no area field. Offline snapshots
are version 1. Latest migration at this branch base is `0010_testing_defect_fixes.sql`.

The revised proposal adds the room economy and a usable minimum expansion UI:
room list, enter/switch, add-room confirmation and rename. A paid room must be
usable on release; do not expose purchases while navigation is unavailable.
This extends the earlier foundation-only scope and overlaps issue #7.
Before implementation, record agreement on the boundary: minimum switching and
area-aware avatar safety here; richer navigation, per-area theme editing and
presentation polish remain #7 work. No GitHub issue or other developer's work
has been modified by this planning revision. The authorized new property-progression
follow-up issue is recorded below; existing issues remain untouched. Their original
free-area/economy assumptions (#1, #9 and #14) require reconciliation at the review
checkpoint rather than being treated as the current approved design.

New art stays in #2, garden presentation in #9, rotation in #3 and pet roaming in
#15. Use existing licensed room-shell assets as the initial fallback for the four
templates, with clear template labels; visual differentiation is a later asset
delivery. Core gameplay continues through Supabase without a FastAPI dependency.

## 3. Data design

### Keep the house; add rooms inside it

Keep physical `rooms`, `room_members`, `room_id` columns and existing public RPC
names for compatibility. New domain/UI language calls that existing entity a
house. Child rooms are stored as `public.areas`; this avoids confusing an
existing house ID with a new child-room ID. Add an assigned house-type policy to
that house row. No table rename or SQL view is needed.

```mermaid
erDiagram
    house_types ||--|{ house_type_rooms : "starter counts and caps"
    area_templates ||--o{ house_type_rooms : allows
    house_types ||--o{ rooms : "rules for each property"
    rooms ||--|{ areas : contains
    area_templates ||--o{ areas : describes
    rooms ||--o{ items : owns
    areas o|--o{ items : "placed in"
    rooms ||--o{ area_purchases : "records spending"
    areas ||--o| area_purchases : "paid creation receipt"
```

| Object             | Proposed responsibility                                                                                                                                |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `rooms`            | Existing house identity, membership boundary and shared wallet, plus assigned house type key/version                                                   |
| `house_types`      | Immutable published policy: key, version, display name and positive maximum total rooms                                                                |
| `house_type_rooms` | One rule per house-type version/template: nonnegative starter count and maximum owned count                                                            |
| `area_templates`   | Stable template key, default label, base expansion price, Fibonacci progression, pricing version, availability and display order                       |
| `areas`            | UUID, house ID, template key, custom name, nullable immutable starter slot and creation time                                                           |
| `area_purchases`   | Immutable receipt: house, area, template, actor, request UUID, normalized intent, charged coins, paid ordinal, pricing snapshot and house-type version |
| `items`            | Existing house ownership plus nullable `area_id` for placement                                                                                         |

`rooms` references a published `house_types(key, version)`; rule rows reference that
same composite key. Do not allow authenticated clients to edit assigned type or
configuration. All current houses receive the same initial type/version, assigned
by trusted provisioning rather than a caller-selected house type.

A type policy must contain a rule for every allowed template. Missing rules mean
not allowed, not unlimited. Validate `0 <= starter_count <= max_count`, total
starter counts no larger than the total cap, and at least one starter living
room. All current rule values are finite integers. Do not introduce `NULL`
meaning unlimited. Technical size/price overflow must fail cleanly.

Published type policies are immutable once assigned: later balance changes
publish a new version and explicitly migrate/review affected houses. Never
silently shrink a limit below existing ownership, delete rooms, or reset starters.
A replay must preserve assigned versions and any separately authorized policy
migration. Quotes include the assigned policy version.

The initial templates are `living_room`, `kitchen`, `bedroom`, `bathroom`.
Adding study/garden later also requires an explicit house-type allowance/cap and
approved starter policy. The current cap counts all owned child areas; an outdoor
quota exception would need an explicit future policy, not a naming workaround.
Availability gates purchases only: disabling a template does not hide owned rooms.

### Future multi-property boundary

The type catalogue is the reusable foundation; it does not remove the current
one-house-per-user membership constraint. New APIs accept explicit house IDs
and verify membership rather than assuming all future properties share one
global active-house record. Do not add new uniqueness rules across houses.

The property-purchase follow-up must separate stable couple identity from
property identity before enabling another house. Recommended future structure:
one couple-level membership, wallet/streak/feed context, and many property
instances, each assigned its own house type. Current data stays on `rooms` until
that separately tested migration. Do not duplicate the couple or reset its coins
to buy another property. Inventory transfers, pet home, house switching,
property prices, starter furniture and cross-property rewards need explicit
future decisions. Current inventory/receipts/counters remain scoped to the
current house; no implicit furniture movement between properties is introduced.

### Important rules

- Allow many `areas` rows with the same house/template. **Do not add**
  `UNIQUE (room_id, template_key)` across all rooms.
- Use nullable `starter_slot` (positive integer for free starters, NULL for paid
  rooms). A unique `(room_id, template_key, starter_slot)` identifies each starter
  while allowing many paid rooms and future types with two starter bedrooms.
  Trusted provisioning creates slots 1 through the configured starter count.
- Find the default living room by template `living_room` and starter slot 1,
  never by custom name, row order or "first room of this type".
- Count all persisted areas in the house for its total cap and all matching
  templates for its template cap. Starter and paid rooms both consume capacity.
  Do not substitute purchase counts for owned room counts.
- Retain `UNIQUE (room_id, id)` on areas and a composite FK from
  `items(room_id, area_id)` to `areas(room_id, id)`. Furniture cannot cross houses.
- A placed item has an area. A stored item has `area_id = NULL`. Inventory is
  shared across all rooms; furniture is never copied when moved.
- Area names are trimmed, nonblank and at most 40 characters under a documented
  client/server length contract. Render as text. Duplicate names are permitted.
- Template, house, identity and starter slot are immutable to clients.
  Members may rename areas through a name-only update grant and membership RLS.
- Clients cannot directly insert/delete areas, edit pricing, forge receipts,
  modify house-type policy/assignment, wallet balances or item ownership.
- Receipts have unique `(room_id, request_id)`, unique purchased `area_id`
  and unique `(room_id, template_key, purchase_ordinal)`. The area must match
  the receipt's house/template through composite references or equivalent
  enforced constraints. Receipts are member-readable and server-written only.
- Paid ordinals start at 1 per house/template and count committed receipts.
  Starter rooms have no paid receipt. No deletion/refund API is introduced;
  future deletion must not reset lifetime pricing or erase purchase history.
- An occupied area cannot be deleted in a way that silently destroys furniture.
  Whole-house deletion must still clean up all owned areas, receipts and items;
  test foreign-key cascade order with these relationships.
- Existing coordinate/flip data is preserved. Server grid/footprint validation is
  a separate follow-up; same-house ownership checks are mandatory now.

### Themes, pets and identity remain predictable

Keep `rooms.wall_key/floor_key` authoritative for the starter living room until
per-area themes are introduced in #7. Other areas use explicit existing default
shell styling; renaming or switching rooms must not overwrite the living theme.
Do not introduce two competing theme authorities.

Pets remain house-owned and physically in the starter living room for this
milestone. Do not duplicate pets in every new room. Simulation must use the
living-room furniture context even if the elected host views another area;
render pet movement only in the living room. Host exit, backgrounding and
reconnection need dedicated tests. Actual roaming and pet area persistence
remain #15 work.

## 4. Purchases: one safe database operation

The app asks for a quote and remaining capacity, shows them to the user, then
confirms through a dedicated
authenticated RPC, provisionally `buy_area`. Pricing has one server authority:
quote and purchase share the same calculation. A frontend estimate is never
accepted as the amount to charge.

```mermaid
sequenceDiagram
    participant U as Player
    participant A as App
    participant D as Database
    U->>A: Choose bedroom and name
    A->>D: Request current quote
    D-->>A: Price, policy version and remaining room capacity
    A-->>U: Show name, template and coin cost
    U->>A: Confirm
    A->>D: Purchase with request ID and accepted quote
    D->>D: Check member, lock house, recheck caps, price and funds
    D->>D: Spend coins, create room, write receipt together
    D-->>A: Receipt and new room
    A-->>U: Open the new room
```

Proposed purchase inputs: house ID, template key, normalized name, client request
UUID, accepted price, accepted ordinal, pricing version and house-policy version.
Accepted price is a
comparison guard, not authority. Authenticate and verify membership before any
purchase or receipt lookup.

Inside one transaction:

1. Lock the house row first. This serializes the couple's room purchases with
   existing wallet spending/rewards. Audit all affected lock paths and preserve
   the existing house-first ordering used by photo reward handling.
2. Look up the house/request UUID. If the same actor and original normalized
   intent already succeeded, return its receipt before checking today's quote.
   Do not charge or create a second room. Reject reused IDs with different intent
   or actor. A retry after a rename still returns the original receipt.
3. Resolve the house's immutable type/version and template rule. Count its
   currently owned total/template rooms under the house lock. Reject a missing
   allowance, full house or template cap before spending. Starter rooms count too.
   All trusted creation/provisioning paths must obey the same lock/invariant;
   direct client inserts remain forbidden.
4. Read/lock the template consistently, count committed paid receipts and compute
   the next ordinal/price. Reject unavailable templates, invalid names and
   arithmetic overflow before mutation. This is separate from capacity counting.
5. Compare accepted price, ordinal, pricing version and house-policy version to
   current values. If changed, return a stale-quote result with no spend and
   require another explicit confirmation. Never silently charge a higher amount.
6. Check funds, debit once, create the empty area and write its receipt. Commit
   all three changes together or roll everything back.

A quote is not a reservation. If both partners buy a bedroom simultaneously,
one may finish first; the other sees the new price and must confirm it.
Purchases of different templates still compete for the same wallet and total
capacity. If only one room slot remains, exactly one concurrent purchase can
succeed, even when the templates differ. If another purchase fills the last slot,
return a clear capacity result instead of offering an impossible new quote.
An exact retry of an already successful request returns its receipt even when
that purchase filled the cap; check idempotency before checking remaining space.

A lost response is an **unknown result**, not proof of failure. Retain the same
request ID and purchase intent until a retry/receipt lookup resolves it.
Persist that unresolved intent in account/house-scoped local storage before
dispatch so a reload cannot lose its request ID; reconcile with the server before
allowing another purchase. This is recovery of an online request, not an offline
purchase queue. Clear cross-account state on sign-out without cancelling a
transaction that may already have committed.
Do not generate a new purchase ID on a timeout, reconnect or repeated tap. If
the player changes the intended purchase, resolve any outstanding one first.
No purchases are queued offline. Disable duplicate taps for UX, but rely on
transactional checks and request IDs for correctness.

Use trusted search paths, qualified references and restricted execution grants
for privileged helpers/RPCs. Reuse `is_room_member`; test real Auth, RLS and
column grants rather than only mocked SQL predicates.

## 5. Existing homes, clients and saved copies

### Upgrade without rebuilding anyone's house

The provisional migration is `0011_house_areas.sql`; recheck current `main`
before implementation/merge and renumber if another issue consumes the number.
Do not edit historical migrations.

```mermaid
flowchart LR
    O["Existing home and furniture"] --> M["Additive upgrade"]
    M --> L["Starter living room: same layout"]
    M --> F["Kitchen, bedroom, bathroom: empty and free"]
    M --> W["Same wallet, pets, photos and membership"]
```

1. Create the initial published house type and template rules, templates, areas,
   receipts, policies and trusted provisioning. Validate policy completeness.
2. Assign existing houses the initial type/version only when unassigned and
   provision its four starter slots. Install the new-house assignment/provisioning
   trigger before starter furniture insertion relies on it. House creation and
   starter provisioning must be atomic.
3. Insert only missing configured starter slots using their unique identity.
   Do not reassign a valid type/version, rename rooms, reset policy/price settings
   or insert starters from a different policy during replay.
4. Backfill only placed items without an area into their own starter living room.
   Stored items remain unassigned. Preserve IDs, coordinates, flips and all
   unrelated business values.
5. Install/validate placement normalization, ownership constraints, indexes,
   purchase RPC and Realtime registration without duplicate publication entries.
6. Assert the assigned policy and expected starter slots exist, total and
   template counts satisfy it, receipts agree with paid areas and old business
   data survives. Existing rows without an assigned policy, or already beyond
   proposed limits, require an explicit reviewed mapping; fail rather than
   deleting rooms or granting surprise exceptions.

Require transactional application and prove rollback with an injected failure.
Phase 1 must settle the actual Supabase/scratch-runner transaction mechanism;
fail-fast execution alone does not prove all-or-nothing application.

Replay means executing the actual SQL again, after a starter rename, paid
duplicate-bedroom purchase, valid non-living placement, pricing change and
separately authorized policy-version assignment.
It must preserve IDs, names, furniture, balances, receipt history, next-price
progression, policy assignment and operator pricing settings. Do not mistake ledger skipping for
an actual replay test. Unexpected legacy drift must fail with an actionable
message rather than dropping data.

### Preserve old placement requests during the transition

| Operation                                 | Required outcome                                     |
| ----------------------------------------- | ---------------------------------------------------- |
| Legacy new placement omits area           | Use its house's starter living room                  |
| Existing placed item patched without area | Keep its current area                                |
| Explicit valid same-house area            | Accept independently of room template/name           |
| Explicit foreign or nonexistent area      | Reject; never silently fall back                     |
| Store an item                             | Clear area; support the old unplace request          |
| Assign area while remaining stored        | Reject, distinguishing inherited area during unplace |
| Clear area while remaining placed         | Reject                                               |

An unmodified old renderer cannot separate furniture across rooms. Compatibility
with the baseline bundle is therefore limited to the migration's living-only
window. **Do not enable multiroom editing or paid expansion for users until the
minimum supported client/update policy is implemented and verified.** Hiding a
button alone does not update an already running old partner session.

Choose and test the upgrade/reload mechanism before implementation sign-off.
Preserve installed-home data and the service worker's offline fallback. Before
this gate opens, mixed baseline/new clients must pass create/join, furniture
purchases, place/move/flip/store and living themes. After it opens, outdated
supported clients must be stopped from editing until updated. Do not claim
arbitrary old binaries can be forced to update without an enforceable mechanism;
if necessary the rollout must wait for a verified coordinated update.

### Offline and room-list completeness

Snapshot version 2 stores real areas, assigned house-type/rule context, the
selected-area context and item associations. Saved capacity/prices are
informational only; an online database check remains necessary to purchase. Preserve version-1 snapshots through an explicit read-only legacy
adapter. Never invent area UUIDs or save an unresolved v1 view as a complete v2
snapshot. Keep mutations blocked during reconnect until valid house/area data
has resolved. Validate selected area ownership; missing selection falls back to
the starter living room. Clear cache/context on sign-out and ignore stale loads.

The room list must not use a hard-coded six-room array even if the initial
policy's cap is six. Load the complete list with deterministic ordering and
pagination when needed; test a valid synthetic larger type across page boundaries.
A saved room list must identify whether it is complete. Offline browsing can use saved rooms only, without pretending unseen
rooms were deleted. Keep whole-house item inventory semantics.

## 6. Frontend, switching and partner updates

Use a stable `activeAreaId` in the device session. Each partner chooses independently;
one person's room change must not teleport the other. Resolve the starter living
room using template and starter slot, even after it has been renamed.

```mermaid
flowchart TD
    H["House session"] --> W["Shared wallet and inventory"]
    H --> T["Assigned house type: starters and caps"]
    H --> R["Rooms: IDs, templates and names"]
    R --> A["This device's selected room"]
    A --> F["Select furniture in this room"]
    F --> G["Draw, collide, select and decorate"]
    A --> P["Show partner only when in the same room"]
```

- A minimum room list supports switching, renaming and adding a room. Show a
  template label alongside custom names so duplicate names are understandable.
- Show house capacity (for example `5 / 6 rooms`) and template capacity (for
  example `2 / 3 bedrooms`) from the assigned policy, with starters included.
- The add-room screen shows current quote, shared balance, chosen template/name
  and remaining capacity. Show full-house, template-limit, insufficient-funds,
  stale-quote, unavailable-template and unresolved-purchase states clearly. A
  name/template change invalidates confirmation. No purchase CTA exists at a cap.
- At a limit, explain the current rule. Do not display an active property-buy or
  house-upgrade action until the future feature exists.
- Use one shared selector for rendering, collisions/pathing, hit testing and
  furniture editing. Keep unplaced inventory and food house-wide.
- Placement writes include the real selected area ID. Cancel drag/edit on room
  change; rebuild navigation and safely position the avatar. Ignore late movement
  or async loads from the previous room.
- Add area identity and switch/session ordering to presence and movement.
  Membership/online status stays house-wide, but avatars and movement are visible
  only in the same area. Ignore invalid foreign area IDs and late old-area packets.
  Missing legacy area metadata resolves only to the starter living room during
  the permitted compatibility window.
- Keep one house channel. Subscribe to area creation/rename as well as wallet
  and item updates. Reload paginated areas/quotes and reconcile pending receipts
  on reconnect. Deduplicate a purchase response and its Realtime insertion by ID.
- Pets render only in the starter living room; the house's elected pet host
  continues that room's simulation independently of the active view.
- Update prompts and rollout gates must work for both partners, installed PWAs,
  background tabs and a partner returning after an offline interval.
- No new art or per-room theme editor is hidden inside this phase.

## 7. Implementation phases and checkpoints

Each phase ends with a reviewable diff, recorded checks and a summary for human
review. Keep phase commits on this issue branch and one eventual PR. Do not
start implementation or publish/release without the applicable authorization.

| Phase | Work                                                | Exit milestone                                                                          | Status                                      |
| ----- | --------------------------------------------------- | --------------------------------------------------------------------------------------- | ------------------------------------------- |
| 0     | House-type/cap and revised product/design agreement | M0: starter type/caps and architecture approved; economy/release gates recorded         | Architecture approved                       |
| 1     | Baseline fixtures and contract rehearsal            | M1: reproducible old homes, safe upgrade runner, purchase/concurrency contracts settled | Complete; checkpoint ready                  |
| 2     | Database, starter migration and room economy        | M2: policy, cap races, upgrade/replay/security and purchases pass                       | Complete; checkpoint ready                  |
| 3     | Usable room expansion and area-aware client         | M3: capacity, buy/name/switch, partner, pet and offline safety pass                     | Complete; checkpoint ready                  |
| 4     | Full acceptance, documentation and PR preparation   | M4: recorded acceptance results and all six CI jobs green on final commit               | Local passed; CI gate in issue PR           |
| 5     | Cross-review and controlled release                 | M5: approved PR, schema/client sequencing and recorded release smoke results            | Not started; release authorization required |

### Phase 0: design checkpoint

- [x] Create issue branch from updated main and record existing architecture.
- [x] Revise six-free-area plan to four starters, repeatable templates, custom
      names and increasing paid expansion.
- [x] Describe safe shared spending, receipts, retries and stale quotes.
- [x] Replace unlimited growth with versioned house-type starter/total/template
      rules; separate future property purchases from this issue.
- [x] User approved the revised design and starter-cottage limits: six rooms
      total; living 1, kitchen 1, bedroom 3, bathroom 2, including starters.
- [x] User approved 200 base and Fibonacci-style paid additions: 200, 400, 600,
      1,000, 1,600. Record this change against the earlier illustrative linear rule.
- [x] User approved the minimum usable expansion design; reconcile the recorded
      #7/#15 boundaries with existing issue descriptions before their implementation.
- [ ] Agree the actual client-update/rollout mechanism before multiroom use.
- [x] Architecture approved on 2026-11-01; user authorized commit/push of this
      plan and Phase 1. Later implementation phases retain their checkpoints.

### Phase 1: baselines and rehearsal

- [x] Use the owned disposable Supabase infrastructure to build a fixture through
      migration 0010 without changing its normal all-migrations default.
- [x] Include new/empty and populated houses, both partners and an outsider,
      stored/placed/flipped furniture, food, themes, balances, photos, streaks,
      pets/eggs and a v1 snapshot.
- [x] Capture IDs/layout/business values; characterize old RPC and PATCH shapes.
- [x] Establish transactional apply/replay and injected-failure rollback.
- [x] Settle cap and price fixtures, overflow boundaries, retry and concurrent
      last-slot contracts without inventing approved production values.
- [x] Include a valid larger synthetic type with multiple starter bedrooms to
      prepare multi-starter/pagination inputs; actual policy/scene implementation
      checks remain Phase 2/3 work.
- [x] Plan complete room loading and the client-update gate proof.
- [x] Keep characterization tests passing; add new feature tests alongside their
      implementation with local red/green evidence.

M1 evidence: owned pre-0011 fixtures, field-preservation assertions, real legacy
HTTP contracts, a fixed v1 IndexedDB specimen, CLI SQL replay/rollback probes,
scratch transaction protection and the linked contract matrix. Full integration and production build checks pass. Phase 2 was authorized at the next human checkpoint.

### Phase 2: schema and purchases

- [x] Add the next numbered migration, initial type/version/rules, assignment and
      starter-slot provisioning/backfill. Allow duplicate templates within caps.
- [x] Add template config, receipt integrity, grants/RLS, area rename and same-house
      item placement, preserving legacy RPCs and placement normalization.
- [x] Implement shared quote/capacity calculation and atomic, retry-safe purchase
      RPC; enforce both caps under the house lock.
- [x] Test exact-cap success, next-purchase denial, missing template allowance,
      renamed-room non-bypass, forged type assignment and immutable policy versions.
- [x] Test per-template progression, renamed/duplicate names, disabled templates,
      insufficient funds, invalid actors and price/count/version changes.
- [x] Test duplicate taps, lost-response retries, altered request reuse, both
      partners buying same/different templates for the last total/template slot and
      competing furniture/egg spends. Retry a success after it fills capacity.
- [x] Test failure after debit/before commit, house deletion, populated upgrade,
      actual replay after purchases/edits and fresh creation through real Auth.
- [x] Run existing pairing, rewards, photo/feeding and wallet regressions.

M2 complete: 101 integration checks pass (96 fresh-schema + 5 upgrade/baseline),
including 50 additions over Phase 1; all six scratch SQL suites pass through 0011. Existing data/layout, ownership, retries, limits and shared spending are
verified. Phase 3 was subsequently authorized by the user; its checkpoint follows below.

### Phase 3: client and minimum usable expansion

- [x] Add typed house policies, templates, areas, quotes, receipts and complete
      room loading without fixed starter-type assumptions.
- [x] Add list/switch/name/purchase confirmation, total/template capacity and handled
      full-house, template-limit, pending, rejected and stale-quote states.
- [x] Add per-device selection and shared furniture selector across all scene uses.
- [x] Add area-aware presence/movement, switch cleanup and living-room pet context.
- [x] Add Realtime area insertion/rename and wallet/receipt reconciliation.
- [x] Add v1 read-only adapter, v2 saved-room completeness and safe reconnect.
- [x] Implement/verify update enforcement before enabling multiroom interaction.
- [x] Cover unit/component and two-user browser journeys, including room/page
      boundaries and purchases whose successful response never reaches the app.

Implementation notes: [Phase 3 client and compatibility](ISSUE_1_PHASE_3_CLIENT.md).

M3: a bought room can be entered, named and decorated without corrupting another
room, overspending, duplicating pets or moving the partner unexpectedly.

### Phase 4: acceptance and review preparation

- [x] Build the baseline bundle from the recorded base in an owned temporary
      source copy; test it on the new disposable schema during the supported window.
- [x] Verify outdated-client handling before opening the expansion gate.
- [x] Run the acceptance matrix and full existing suites; keep all sixteen
      fixed-defect regressions as ordinary passing tests.
- [x] Update GUIDE, PROJECT_SPEC, CLAUDE and testing docs to the implemented
      behaviour; distinguish expansion prices from furniture catalogue pricing.
- [x] Rebase/recheck main and migration numbers; record final commands/artifacts.
- [x] Prepare one authorized PR, `Closes #1`, with migration number, agreed #7
      scope boundary, deployment steps, recovery and actual limitations.

M4: local checks and all six CI jobs pass on the reviewed implementation commit.
No new GitHub issue edits, PR publication or pricing-owner messages are authorized
by this document revision alone.

### Phase 5: review and release

- [ ] Obtain Suryaansh's approval and final green CI.
- [ ] Coordinate the manual schema step with Vercel's automatic main deployment;
      hold promotion if needed so the new client never precedes its schema.
- [ ] Record approved pricing, migration/operator, recovery point, client version
      and the multiroom enablement/update gate.
- [ ] Apply hosted SQL only as a separately authorized release action.
- [ ] Smoke-test old layout, four starter rooms, purchase/retry, rename/switch,
      decorate/store, partner synchronization, themes, photos, pets and offline.
- [ ] Record physical iPhone checks separately from browser WebKit results.

Prefer disabling new purchases and reverting to a compatible frontend while
keeping additive data if recovery is needed. After multiroom data exists, the
recovery client must be area-aware; the original single-room bundle is unsafe.
Never drop bought rooms, receipts or area associations
to "undo" a client release. Review wallet repair/refunds explicitly if needed.

## 8. Acceptance and testing matrix

| Behaviour                           | Required evidence                                                                                                                               | Layer                               |
| ----------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------- |
| Four free starters exactly once     | Create, join, repeated login, upgrade and replay preserve one starter of each type; no extra reward/furniture                                   | SQL + real integration              |
| Repeated templates and custom names | Multiple bedrooms with distinct IDs, any valid names, duplicate names allowed; rename never changes template/default/pricing                    | SQL + component/browser             |
| Independent increasing prices       | Starter free; successive paid ordinals use that template's Fibonacci progression; other templates unaffected                                    | SQL + integration                   |
| Complete room list                  | Valid larger-type fixture across pages; no hard-coded cottage size, missing rows or misleading offline completeness                             | Unit + browser                      |
| House-type policy                   | Four starters from assigned type; valid larger synthetic type with multiple starter slots; invalid/missing rules and forged assignment rejected | SQL + integration                   |
| Total and template caps             | Starters count; last allowed room succeeds, next denied without spend; rename/template spoof cannot bypass                                      | SQL + integration                   |
| Capacity races                      | Both partners compete for last slot across same/different templates; at most one new receipt/room; retry returns already committed receipt      | Concurrent integration              |
| Ownership and grants                | Anonymous/outsider denied; members may rename; no direct area creation, template edit, wallet/receipt forgery or cross-house placement          | Authenticated HTTP + SQL            |
| Atomic purchases                    | Debit, area and receipt all commit or all roll back, including injected mid-operation failure                                                   | Integration                         |
| Retry safety                        | Same request returns same receipt; different intent rejected; no duplicate spend after double tap/timeout/reconnect                             | Integration + browser               |
| Concurrent shared spending          | Same-template stale quote, last-slot/different-template buys, item/egg spends and rewards preserve balances, caps and progression               | Concurrent integration              |
| Quote safety                        | Insufficient funds, config/version changes, disabled template, invalid name and overflow never cause hidden higher charges                      | Integration + component             |
| Migration preservation              | Same item IDs/positions/flips, balances/pets/photos/themes; actual replay preserves purchased rooms and price config                            | Upgrade/replay integration          |
| Room isolation                      | Furniture drawing/collision/selection, avatar visibility, stale packets and drag cleanup follow selected room                                   | Unit + two-user browser             |
| Pet continuity                      | Pets exist only in starter living room; host simulation survives viewing another area and reconnect                                             | Unit + two-user browser             |
| Compatibility and rollout           | Baseline client works within living-only window; proven update gate before multiroom use                                                        | Mixed-client production/PWA browser |
| Offline                             | v1 read-only restore, v2 selected-area/room completeness, pending purchase resolution and sign-out isolation                                    | IndexedDB + PWA browser             |
| Existing rules                      | Two-person cap, wallet/rewards, photos, pets and all tracked defect regressions remain correct                                                  | Full suites                         |

Check saved state, not just HTTP status. Use typed scoped fixtures, controlled
failure injection and bounded condition polling. Disposable tests must clean up
their own resources only; do not read personal dotenv files or use hosted data.

### Planned commands

Use pinned Node, the documented Python environment and owned runners in
[TESTING.md](TESTING.md). These are implementation checks, not results from this
documentation revision.

From `frontend/`:

```sh
npm run format:check
npm run lint
npm run typecheck
npm run test:coverage
npm run build
npm run test:db
npm run e2e
```

From `backend/`:

```sh
python -m ruff check .
python -m ruff format --check tests integration
python -m pytest -q --cov --cov-report=term-missing --cov-report=xml --cov-report=html
python -m pytest -c pytest-integration.ini -s --junitxml=test-results/integration.xml
```

Add owned upgrade/replay scenarios to discovery or document their runner here.
Fresh-install coverage alone does not demonstrate a safe populated upgrade.

## 9. End product, decisions and actual results

The revised end product is a shared starter house with four free rooms, a
versioned house-type policy, finite total/template caps, additional permitted
rooms bought from shared coins, per-template increasing prices, custom names and
a minimum UI to use purchased rooms. Different property purchases remain a future
feature; this issue supplies their reusable type/cap foundation.
Furniture remains house-owned. Existing data and supported caches survive the
migration. New art, per-area themes, room selling and roaming pets are separate.

- [ ] Architecture, actual caps/prices, #7 overlap and update policy approved.
- [ ] M1 through M4 have reproducible passing evidence.
- [ ] No expected-failure marker hides an unfinished requirement.
- [ ] Reviewer approval and CI linked to the final implementation.
- [ ] Release either performed with recorded checks or explicitly pending.
- [ ] Device-only checks state actual results or remain clearly unperformed.

### Decision log

| Date       | Decision / checkpoint        | Outcome                                                                                                                                      |
| ---------- | ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-11-01 | Branch setup                 | Main updated to `1ab1797`; issue branch created there                                                                                        |
| 2026-11-01 | Original design commit       | `159a57a` recorded six free unique areas and a living-only client                                                                            |
| 2026-11-01 | User requirement revision    | Four free starters, expandable room count, repeated templates, rising per-template prices and custom names replace that product model        |
| 2026-11-01 | Revised engineering proposal | Stable room IDs, starter marker, template config, receipts, atomic quote-checked purchases and minimum usable switching                      |
| 2026-11-01 | Capped-house requirement     | User replaced unlimited expansion with common starter type, total/template caps and future purchasable properties                            |
| 2026-11-01 | Property follow-up           | Created [#27](https://github.com/suryaansh2002/pocket-home/issues/27), assigned to aish21; future property purchases remain outside #1       |
| 2026-11-01 | Product values               | Caps and 200-coin base/Fibonacci progression approved; expansion remains off pending client readiness                                        |
| Pending    | Cross-issue scope            | Agree minimum switcher/presence here versus #7 polish; coordinate pets and economy boundaries                                                |
| Pending    | Client rollout               | Select and prove enforceable update/enablement mechanism                                                                                     |
| 2026-11-01 | Phase 1 checkpoint           | Complete: 291 frontend, 94 backend unit, 51 integration tests and five scratch SQL suites pass; production build passes; wait before Phase 2 |
| 2026-11-01 | Architecture approval        | User approved capped-house design and authorized plan commit/push plus Phase 1                                                               |
| 2026-11-01 | Runner and migration number  | Main rechecked; 0011 available and added; recheck/renumber before merge if another issue consumes it                                         |

### Phase 2 implementation record

- Added `0011_house_areas.sql`: five tables, four starter slots, policy publication,
  composite furniture ownership, membership RLS and restricted column/function grants.
- Added `get_area_quote`, `buy_area` and `set_item_placement`; legacy signatures
  remain unchanged. The house-level `area_expansion_enabled` switch defaults off.
- Confirmed user authorization for temporary DB tests only: run one five-container
  Supabase stack at a time, then scratch Postgres. No preview or hosted SQL.
- All 49 new fresh-schema area checks and the 47 existing fresh-schema checks
  pass. Five populated-upgrade/baseline checks pass, including the actual 0011
  failure/upgrade/replay. Each owned Supabase project was stopped before the next.
- Permanent `published_at` freezes a policy even after its last assigned house
  leaves; changes require a new version.
- [Database/API and operator notes](ISSUE_1_PHASE_2_DATABASE.md) describe the exact
  transport, error contracts and safe rollout boundary.

### Phase 2 checkpoint (2026-11-01)

Final compatibility assertions also passed a focused real-HTTP rerun covering
legacy move/flip/store/re-place requests that omit `area_id`:
`backend/test-results/phase2-legacy-placement.xml`. The 101 integration total
counts distinct cases; this rerun is not counted as another case.
Migration allocation was rechecked against `origin/main` at `1e6f20a` (no 0011
collision). The issue branch retains its recorded base; rebase on current main
before the issue PR as planned.

The verified working tree is based on `ab20889`. The user approved 200-base
Fibonacci pricing and sequential temporary DB tests. New schema, RPCs and fifty
integration additions pass; no expected-failure markers are used. New room
controls, Realtime area handling, scene isolation, v2 caches and minimum-client
UX are Phase 3 work. No hosted migration, PR/CI run or physical-device result is
claimed. Local preview remains deferred by user instruction.

### Phase 3 implementation record

- Merged `origin/main` at `1e6f20a` into this issue branch (`e838a56`), retaining
  the latest reconnect-banner fix and the existing phase history.
- Added complete typed room/policy loading, device-local selection, room list,
  names, capacity and quoted purchases with durable retry/receipt recovery.
- Furniture rendering, collision and editing use the selected room; presence
  includes room IDs/visit epochs. Pets continue in the living-room context even
  while their host visits another room.
- Added read-only v1 cache adaptation, validated v2 house/selection snapshots,
  serialized writes/sign-out clearing and live-context checks before mutations.
- Added regressions for changing selection during a read, late account/item
  responses, stale movement, concurrent metadata events and auth/gateway failures
  while recovering an uncertain purchase. The latter two failed before their fixes.
- Authenticated browser requests confirm the existing database rejects legacy
  direct placement writes after enablement, while the new placement RPC works.
  Actual baseline-bundle/PWA rollout acceptance remains Phase 4.
- Temporary browser projects ran sequentially with one six-container stack at a
  time, one worker and owned app/test API processes. Interactive preview and
  hosted migration remain off. Details: [Phase 3 notes](ISSUE_1_PHASE_3_CLIENT.md).

### Phase 3 checkpoint (2026-11-01)

M3 complete: purchased rooms can be entered, named and decorated with local
selection, separate furniture/collision, area-aware partner visibility and living
pets. All twenty distinct browser journeys have passing evidence for each engine
across the full and targeted runs below. The final targeted run used the final
RPC/realtime fixes; the final offline suite passes in both engines. There are no
expected-failure markers for this work.

Superseded harness failures were corrected: a selector assumed an ordering for
generated UUIDs, the iPhone install prompt obscured offline navigation, and
reloading during metadata requests produced cancelled cross-origin errors.
Offline setup now awaits live loading/network quiescence before deliberately
cutting the connection. Cold restore, read-only controls, browsing, reconnect,
sign-out clearing and service-worker update assertions remain in place. The
Windows Vite cache failure was fixed with a cache inside the owned source copy.
An interrupted committed purchase is simulated as an upstream 503 response.

Commands: frontend `format:check`, `lint`, `typecheck`, `test:coverage`, `build`;
backend `ruff check .`, `ruff format --check tests integration`, `pytest -q`.
Browser runs used `node node_modules/tsx/dist/cli.mjs scripts/test-browser.ts`
with `--project=chromium`, then `--project=webkit`, followed by both-engine
area/pet/reconnect and offline reruns, always one worker/owned stack at a time.
The schema was unchanged; Phase 2 SQL/upgrade/integration results remain historical
evidence, not a fresh Phase 3 full database-suite result.

Stop here for human review. Phase 4 must still build/test the actual baseline
bundle/PWA, complete release acceptance, recheck main/migration allocation and
prepare the single issue PR. Expansion remains disabled by default. No PR, CI,
hosted release or physical iPhone result is claimed. All temporary services are
stopped; no interactive preview was started.

### Phase 4 local checkpoint (2026-11-01)

The user authorized Phase 4 and sequential temporary test services. The exact
recorded pre-area bundle now participates in a real mixed-client/PWA upgrade
journey, including legacy placement/theme requests, old-write rejection and
read-only v1-to-live-v2 recovery. Main remains `1e6f20a`, already contained in this
branch; 0011 remains unallocated on main. No history rewrite was needed.

Local results: 350 frontend tests / 45 files; 105 backend unit tests with 100%
application coverage; 96 fresh and five upgrade/baseline integration checks;
eleven migrations and six SQL suites; format/lint/typecheck and production/PWA
build. All 21 Chromium cases passed. WebKit's 20 existing cases passed; its
service-worker outage injection was corrected and the final upgrade case passed
in both engines (2/2). No expected-failure markers or retries hide a requirement.
All test services were stopped and Docker/process checks confirmed cleanup.

[Acceptance evidence](ISSUE_1_PHASE_4_ACCEPTANCE.md),
[review-ready PR description](ISSUE_1_PR.md) and
[operator/recovery checklist](ISSUE_1_RELEASE_CHECKLIST.md) are complete.
The phase opened draft PR #34 from this same branch for the six CI jobs;
its current-head checks are the authoritative remote evidence for M4. Phase 5,
reviewer approval, merge, hosted SQL, enablement and physical-device checks remain
separate. The interactive preview stays off.

### Results ledger

| Check                                        | Actual result                     | Evidence / next action                                                                                                                  |
| -------------------------------------------- | --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| Base and branch                              | Verified previously               | Branch created from recorded updated-main SHA                                                                                           |
| Original planning commit                     | Committed                         | `159a57a`; application implementation absent                                                                                            |
| Phase 1 docs                                 | Passed                            | Prettier, 25 local links across four docs, balanced fences and clean whitespace checks                                                  |
| Revised architecture approval                | Approved                          | User accepted design, Phase 2 and 200-base Fibonacci pricing                                                                            |
| Database schema/RPCs                         | Phase 2 implemented               | 0011 added; frontend controls are Phase 3; expansion defaults off                                                                       |
| Phase 1 frontend unit/component suite        | Passed                            | 291 tests / 39 files; coverage 58.69% lines, 60.14% branches                                                                            |
| Phase 1 backend unit suite                   | Passed                            | 94 tests; application coverage 100% lines/branches                                                                                      |
| Phase 1 scratch database                     | Passed                            | Ten actual migrations and five SQL suites with atomic migration execution                                                               |
| Phase 1 real Supabase integration            | Passed                            | 51 tests, including four new old-schema/rehearsal tests; `backend/test-results/integration.xml`                                         |
| Phase 1 production build                     | Passed                            | TypeScript, Vite and PWA build complete                                                                                                 |
| Phase 2 frontend checks                      | Passed                            | 291 tests / 39 files, format/lint/typecheck and production/PWA build                                                                    |
| Phase 2 backend unit/static checks           | Passed                            | 94 unit tests, Ruff lint and formatting                                                                                                 |
| Phase 2 fresh Supabase                       | Passed                            | 96 tests; `backend/test-results/phase2-integration.xml`                                                                                 |
| Phase 2 populated upgrade/baseline           | Passed                            | 5 tests; `backend/test-results/phase2-upgrades.xml`                                                                                     |
| Phase 2 scratch SQL                          | Passed                            | Eleven migrations and six suites, including house-area regression coverage                                                              |
| Phase 2 local resources                      | Cleaned                           | Supabase projects stopped sequentially, scratch container removed; no preview started                                                   |
| Phase 2 docs                                 | Passed                            | Prettier, local links/fences and whitespace verified; API/operator and product docs aligned                                             |
| Phase 3 frontend unit/component/static       | Passed                            | 350 tests / 45 files; format/lint/typecheck; coverage 64.02% lines, 63.08% branches                                                     |
| Phase 3 backend static/unit                  | Passed                            | 94 tests; Ruff lint and format; application backend unchanged                                                                           |
| Phase 3 production/PWA build                 | Passed                            | TypeScript/Vite build; 49 precache entries                                                                                              |
| Phase 3 complete Chromium run                | Passed                            | 20/20; `frontend/test-results/phase3-chromium.xml`                                                                                      |
| Phase 3 WebKit complete run                  | Superseded fixture failure        | 19/20; offline install prompt initially intercepted navigation                                                                          |
| Phase 3 final feature rerun                  | Feature checks passed             | 11/12; area/pet/reconnect cases passed in both engines; WebKit offline needed settled navigation                                        |
| Phase 3 final offline/PWA suite              | Passed                            | 8/8 in both engines; `frontend/test-results/phase3-offline-final.xml`; supersedes offline fixture failures                              |
| Phase 4 frontend/backend static/unit/build   | Passed                            | 350 frontend, 105 backend; build and static checks pass                                                                                 |
| Phase 4 database                             | Passed                            | 96 fresh + 5 upgrade/baseline; 11 migrations and 6 SQL suites                                                                           |
| Phase 4 browser acceptance                   | Passed across full/rerun evidence | 21 distinct cases per engine; final old-client/PWA rerun 2/2                                                                            |
| Phase 4 local resources                      | Cleaned                           | No containers or owned app/API/test processes; preview off                                                                              |
| Phase 3 local resources                      | Cleaned                           | No containers or owned browser/app/API processes remain; interactive preview off                                                        |
| Issue PR / CI                                | Draft PR #34                      | [Current branch PR/checks](https://github.com/suryaansh2002/pocket-home/pull/34); six green jobs on its current head remain the M4 gate |
| Future property issue                        | Created                           | [#27](https://github.com/suryaansh2002/pocket-home/issues/27); open and assigned to aish21                                              |
| Hosted migration / release / physical iPhone | Not performed                     | Separate reviewed release action                                                                                                        |

Historical results in [TESTING_PHASES.md](TESTING_PHASES.md) are not fresh results
for this issue. Keep the ledger honest as implementation proceeds.

### Future property-purchase follow-up

[Issue #27](https://github.com/suryaansh2002/pocket-home/issues/27), created and
assigned to aish21, covers property catalogue/purchases, alternate starter
layouts and size limits, couple-versus-property ownership migration, switching,
wallet and inventory/pet rules, anti-farming, safe retries and release checks.
It depends on the foundation
of #1, usable switching from #7 and coordinated economy values from #14.
It does not block the current capped starter-house implementation.

### Phase 1 verification notes

- The new scratch-runner transaction regression failed before the flag was added
  and passed afterward. Its discovery assertions no longer hard-code ten migration
  files, so the future 0011 will not require a manual runner-test list update.
- Initial targeted integration run: three passed, one failed because the CLI
  error text was on stdout. The redacted diagnostic handler now includes both
  streams; final verification uses the full integration suite.
- No new feature tests are committed as expected failures. House policies,
  receipts and actual upgrade SQL remain Phase 2 work.
- Browser/hosted/device checks have not been performed for this phase. CI runs
  when the authorized issue PR is opened; branch pushes alone do not trigger it.

Phase 1 verification was run against the implementation working tree based on
`241876b`, before its checkpoint commit. Commands: frontend `format:check`,
`lint`, `typecheck`, `test:coverage`, `test:db`, `build`; backend `ruff check .`,
`ruff format --check tests integration`, ordinary pytest with coverage and full
`pytest -c pytest-integration.ini -s --junitxml=test-results/integration.xml`.
The first focused run's failed diagnostic assertion is superseded by the full
51-test passing integration report. Backend application coverage is 100% lines
and branches; frontend coverage remains the existing baseline. No browser/CI,
hosted SQL, device or house-feature acceptance results are claimed.

## 10. References

- [Issue #1](https://github.com/suryaansh2002/pocket-home/issues/1) and [working agreement](../CONTRIBUTING.md).
- [Testing commands and isolation](TESTING.md), [defect register](TESTING_DEFECTS.md), [device checklist](TESTING_DEVICE_CHECKLIST.md).
- [PostgreSQL constraints](https://www.postgresql.org/docs/17/ddl-constraints.html), [row security](https://www.postgresql.org/docs/17/ddl-rowsecurity.html) and [Supabase migration workflow](https://supabase.com/docs/guides/deployment/database-migrations) are implementation reference links; verify current API details when implementing.
