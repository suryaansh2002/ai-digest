# Issue #116: favourites, collections and saved arrangements (design for review)

Issue: [#116](https://github.com/suryaansh2002/pocket-home/issues/116)

Branch: `feature/116-favourites-collections`, from main `bdffd50` (2026-11-13). Design reviewed and approved by the
user the same day.

## The problem (verified in the repo)

- The Shop's Furniture and Decor tabs list **every** purchasable piece in one grid: **88 furniture and 62 decor
  pieces** today (164 catalogue rows in all), with no search, no grouping and no way to mark what you like. The
  catalogue has grown a lot since the Shop screen was written.
- The Edit Inventory lists your stored pieces grouped by type, also with no search or filter.
- The catalogue has **no collection or room tag**: `catalog.ts` only knows a piece's kind, placement and size.
  (Item keys do hint at it: `bedroom_*`, `kitchen_*`, `bathroom_*`, `study_*` and so on, but not consistently:
  `bed_*`, `sofa_*`, `rug_*` and `lamp_*` carry no room.)
- Per-device preferences already live in `localStorage` (`lib/settings.ts`, `data/nudge.ts` and others) as "a
  convenience, not important data".

## First phase (this PR): find things, and keep favourites

### 1. Collections, as filter chips under the Shop tabs and in Inventory

- A single table, `src/game/collections.ts`, gives every furniture and decor piece **exactly one collection**:
  **Bedroom, Kitchen, Living room, Bathroom or Study** (there is no outdoor art yet, that is #9). Chips: **All,
  Favourites**, then the collections that have pieces in that tab.
- A unit test fails if a purchasable piece has no collection, so a new piece cannot be added without choosing one.
  It is client-side metadata only: no database, server or catalogue-seed change.

### 2. Search

- One text box (16px, so iOS does not zoom) that matches the piece name, case-insensitively, with a clear button
  and an "Nothing matches" empty state. It combines with a collection chip.

### 3. Favourites

- A ★ toggle (44px target, labelled "Favourite X" / "Remove X from favourites") on each Shop card and Inventory
  row, and a **Favourites** chip that shows only starred pieces.
- **Personal and on this device**, stored in `localStorage` under a key that includes the account and the house,
  so another account on the same phone never sees them and a reload keeps them. Bounded (at most 200 keys) and
  pruned of keys that no longer exist in the catalogue. Works offline. Not shared with the partner, not synced.
- Counts stay truthful: the Shop still shows "x2 owned"; Inventory still groups copies; and a filtered list says
  "Showing 12 of 40" so a filter never looks like missing furniture.

### Layout and behaviour

- Chips scroll sideways like the existing tabs; the search box sits under them; nothing shifts the room.
- Reduced motion and sounds: no new animation; a star toggle uses the existing quiet panel sound only if sound
  is on.

## Not in this phase: saved arrangements (design notes only)

A "reading corner" layout would be saved as **relative offsets** from an anchor, using only supported native views.
**Applying** would first show a **preview** (missing ownership, bounds, overlap, blocked paths, items a partner
changed), never auto-buy, never duplicate and never move a partner's furniture silently, and would run as **one
guarded server-side operation with expected revisions**, so a stale or cancelled apply leaves **no partial
placement**. That needs a migration and RPC, so it gets its own design and PR after this phase.

## Tests planned

- Unit: every purchasable piece has one collection; filter, search and favourites combine correctly; counts and
  the "Showing N of M" text; the favourites store (per account and house, bounded, pruned, survives a reload, not
  visible to another account, safe when `localStorage` is unavailable).
- Component: the Shop and Inventory with chips, search and stars (labels, 44px targets, empty states).
- Browser, Chromium and WebKit, phone sizes: filter and search the Shop, star a piece, reload and see it kept,
  star from Inventory, nothing moves the room, buying and placing still work.
- Full local pre-PR gate on the exact commit. A real iPhone is not checked and stays listed as open.

## Decisions (2026-11-13, from the user)

1. **Favourites are personal and on this device** (no database change).
2. **Collections are by room** (Bedroom, Kitchen, Living room, Bathroom, Study).

Implementation proceeds on this plan, on this branch, with one PR and the standing exact-commit local gate.
