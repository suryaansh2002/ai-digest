# Issue #7 — Phase 4: shared rooms, offline styles and lifecycle

Status: **M4 complete** (2026-11-06). Stop before Phase 5.
Branch: `feature/7-area-switcher`. Phase 3 checkpoint `bc3590a` is pushed.
One branch and one eventual PR remain the agreed workflow.

## What changes for players

Each person keeps their own selected room. Confirmed room styles catch up after
a connection interruption. The complete house opens offline with its last saved
styles, while changes remain disabled. Local previews are never shared or saved.

```mermaid
flowchart LR
    A[Confirmed room styles] --> B[Your saved offline house]
    A --> C[Partner's house data]
    B --> D[Browse every saved room offline]
    C --> E[Partner keeps their own selected room]
    F[Your private preview] --> G[Cancel or explicitly Apply]
    G -->|Confirmed Apply only| A
```

## Save format and compatibility

The writer uses **v4** when the server supplies contract 1 and complete per-room
wall/floor keys and revisions. It continues writing v3 on a genuinely older
server, preserving historic behaviour without inventing a capability or revision.
The single existing IndexedDB key and debounced/serialized writer are reused.

| Saved version | How it opens |
| --- | --- |
| v1 | Read-only living-room projection, including an old writer that received modern server fields |
| v2/v3 without style fields | Historic living-room pair; original default pair in other rooms |
| v2/v3 with modern fields | Preserve every validated independent pair and revision |
| v4 | Require complete room styles, known contract and complete house metadata |
| Malformed or unsupported contract | Reject the copy; never silently reinterpret it as historical omissions |

Unknown future catalogue keys remain stored exactly. Existing safe artwork
fallbacks draw them without constructing asset URLs or rewriting unrelated data.
Reading/hydration does not rewrite the original saved value.

```mermaid
flowchart TD
    A[Read saved copy] --> B{Which format?}
    B -->|v1| C[Use saved living-room projection]
    B -->|v2 or v3| D{Modern style fields present?}
    D -->|No| E[Historic room styles]
    D -->|Yes| F[Validate every pair and revision]
    B -->|v4| F
    F -->|Valid| G[Open every saved room read only]
    F -->|Invalid| H[Reconnect to load the house]
    C --> I[Open living room read only]
    E --> G
```

## Findings fixed

1. A v1 client can save a modern room row through `select('*')`, but it has no
   area collection. The modern capability previously made its offline living
   room render defaults. Hydration now removes only that capability from its
   in-memory legacy projection; the saved copy and furniture contract stay intact.
2. Area refreshes previously accepted partial modern style rows. A malformed
   response now fails readiness while retaining prior confirmed rows. The writer
   independently refuses malformed styles, protecting the last good cache.
3. An obsolete account's realtime cleanup could reset the next account's live
   partner. Cleanup now checks ownership and is idempotent. Final review added
   two regressions to ensure the departing session still clears its own cached
   partner on sign-out or saved-copy hydration, while preserving a different
   account's newer presence. Both failed against the initial scope-only guard;
   the corrected identity check passes them and the other teardown checks.

Full metadata refreshes retain higher confirmed revisions, while still accepting
new names and preserving a selection made during the request. Existing reconnect
and fresh-presence rules are reused; there is no automatic partner following or
second room channel. Native room fades continue to cancel superseded work.

## Checkpoints

- [x] Push Phase 3 on the same feature branch.
- [x] Add v4 writer and validate all compatible saved formats.
- [x] Preserve historical styles and mixed-version old-writer data.
- [x] Reject malformed modern reads/writes without replacing confirmed data.
- [x] Regress monotonic refresh, stale-account teardown and presence expiry.
- [x] Regress subscription cleanup across repeated realtime mounts.
- [x] Pass all frontend checks with at most two unit workers.
- [x] Complete Chromium verification and capture its actual screenshots.
- [x] Complete WebKit verification on separately owned stacks.
- [x] Capture and visually review actual offline/reconnect/lifecycle screenshots.
- [x] Record browser resource and frame-sampling results without claiming phone FPS.
- [x] Stop every owned test process/container and Docker Desktop started here.
- [x] Mark M4 complete; commit/tag this checkpoint and stop before Phase 5.

## Verification and findings

**1,005 frontend tests / 99 files passed**, including 28 new cases. These cover
v4 IndexedDB round trips, browsing all saved rooms read only, historic v2/v3,
modern fields received by old writers, the migrated-server v1 projection,
unknown keys, ten malformed v4 cases, partial modern v2/v3, draft privacy,
offline/reconnect cleanup, monotonic delayed reads, malformed live reads,
stale-account teardown, fresh/departed presence and repeated subscription cleanup.
Type checking, lint, formatting and generated catalogue/guide verification pass.
The existing furniture snapshot fixture deliberately remains v3 so historical
compatibility continues to be exercised independently of the new writer.

The three new native-browser journeys passed in Chromium and WebKit: production PWA cold starts,
independent styles while disconnected, partner departures/returns, repeated
navigation/previews, native fade supersession and repeated game disposal.
Resource checks inspect the actual Phaser texture keys, object count, event
listener counts, active channel, tile count, canvas count and native animations.
Frame samples describe this local automated browser only.

The user approved Phase 4 temporary verification: one disposable Supabase/
Realtime stack (up to six containers), owned API/app servers and sequential
Chromium/WebKit. The first Chromium run passed eight existing styling/offline
journeys, then exposed an older artwork journey computing a floor click before
Edit's canvas resize settled. The production-only coordinate helper now waits
for canvas/host geometry and two rendered frames, retaining the first click and
strict fridge flip assertions. Its outdated room-name assertion now checks the
Current room label, matching Phase 3's thumb control. The corrected Chromium
run passed all 20 selected journeys in four minutes, including the three new
shared/offline/lifecycle cases, six pet-touch cases, navigation, artwork,
placement, the real v1 PWA upgrade to v4 and existing offline behaviour.
Three additional styling journeys passed in the first run; their production
code stayed unchanged. Logs/reports are retained under the ignored
`frontend/test-results/issue-7/phase-4/` directory.

The lifecycle test measures a settled joined channel, not a transient foreground
rebuild. Missing/duplicate/permanently unjoined channels still fail. Within one
game, texture keys must stay exactly equal. A remounted game replaces its Text
texture's random UUID; remount checks normalize only those generated names,
retain their count and compare sorted shipped keys and every other resource.
The earlier failed attempts remain recorded rather than hidden as retries.

The first WebKit run passed all three styling journeys and placement, then
reported access-control request-abort errors during the existing rotated-sofa
cold-start test. Its controlled shutdown now pauses realtime, waits for drained
HTTP requests, closes the live document, drains unloading work, then switches
offline. The strict uncaught-error assertion is retained and now includes actor/
page provenance; other journeys still cut transport with the app open. The older
artwork test also reloaded during the administered expansion's metadata refresh.
It now waits for the actual enabled Kitchen entry instead of those unnecessary
initial reloads, and verifies the exact debounced flipped-fridge copy before its
service-worker reload. An intermediate attempt paused realtime before that live
reload; this blocked subscription-driven initial item loading and correctly
failed the strict saved-pose assertion. That early pause was removed. Realtime
is quiesced only after the complete live copy, for the offline cold start.

The final artwork sequence passed **three sequential WebKit repetitions**
(`webkit-6.log`, 1.4 minutes) and the final Chromium offline set. No skips,
expected-failure markers, test retries, error filtering, forced clicks or weaker
pose/write assertions were added. Stage annotations retain future failure
provenance.

There are **23 distinct passing journeys per engine** across the selected runs.
Chromium's broad set passed 20 in four minutes (`chromium-4.log`), its three
styling journeys passed earlier, and the final nine-check offline/shared set
passed in 1.6 minutes (`chromium-5.log`) after the final ownership/test fixes.
WebKit's three styling cases and placement passed in `webkit-1.log`; five
offline cases passed in `webkit-2.log`; fourteen pet/navigation/shared/upgrade
cases passed in `webkit-3.log`; the corrected artwork case passed repeatedly
in `webkit-6.log`. Earlier failed attempts remain in the ignored logs.
The final full frontend run is `frontend-final.log`. Final lint, typecheck,
formatting, catalogue/guide verification (163 rows) and production/PWA build
pass; the existing large-chunk advisory remains.

Chromium's successful resource report has identical before/after values:
one canvas, 192 tiles, 25 textures, 201 objects, no settled tween/fade and
opacity 1. Input/scene/game/resize listener counts and the single joined channel
remain unchanged across 72 switches and eight preview/cancel cycles; three game
remounts also pass. Median frame interval is 16.7 ms before and after, with
16.7/16.8 ms p95, from 60 local samples per side. WebKit has the same resource
counts and no growth; its local median is 27/25 ms and p95 31/30 ms. These are
local browser intervals, not physical-phone FPS or proof of the 60 FPS device
target. The raw reports are linked from the preview.

The [read-only preview](issue-7/phase-4/preview.html) contains actual successful
screenshot attachments. Its 22 PNG files match the successful Chromium 5 and
WebKit 3 report bodies byte for byte; all local links and PNG signatures pass
validation. It embeds no script or app. The images were visually reviewed;
the gallery HTML was structurally checked without launching another browser.
All owned accounts/rows/uploads and containers were cleaned, all app/API/browser
processes stopped, and Docker Desktop stopped. The unrelated pre-existing
VS Code Node process was left untouched. No hosted data or persistent preview
was changed or started. Installed Windows WebKit's known
resized-WebGL display-buffer limitation remains separate from DOM/control and
simulation verification. Physical iPhone visual/performance acceptance and the
full exact-clean-commit pre-PR gate remain Phase 5 work.

## Next phase

Phase 5 records final acceptance/release/recovery notes, runs all 25 local gate
stages on the exact clean commit, stops its approved temporary services and
opens the single issue #7 review PR. Physical iPhone visual/listening/performance
checks must be recorded separately, including any that remain unperformed.
