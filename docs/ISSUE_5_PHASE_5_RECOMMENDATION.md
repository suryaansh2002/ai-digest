# Issue #5 Phase 5: character creator and wardrobe recommendation

Date: 2026-11-05. Branch: `feature/5-wardrobe-sprite-research`.

Status: recommendation and implementation handoff prepared. The user authorized
Phase 5 after the Phase 4 results. Production adoption, final visual settings and
the proposed #13 scope still need review. No production feature, migration,
GitHub issue change, persistent preview or new service is delivered in this phase.

## The recommendation in simple terms

Use **Ordinary Bumblebee's modular artwork** for the first character creator.
Let players choose their skin, hair, eye colour and clothes independently. Combine
the chosen pieces into two finished animation sheets, then reuse those sheets
while the character moves. Keep the four existing characters available.

```mermaid
flowchart LR
    A[Choose your look] --> B[Choose your clothes]
    B --> C[Combine the pieces once]
    C --> D[Reuse the finished character while moving]
```

Recommend implementing the basic creator and wardrobe **together in #13**, with
separate Person and Clothes sections. They need the same artwork, preview,
validation, save operation and partner sync. A second creator issue would
duplicate that foundation. This is a proposed scope clarification for review;
the GitHub issue has not been edited. Advanced sliders remain in #63.

The choice is conditional on accepting the proof's taller, rounder character
style in the room. Technical tests cannot make that visual decision for the user.

Review the [eight looks](issue-5/proofs/looks.png),
[legacy comparison](issue-5/proofs/legacy-comparison.png) and
[animated directions](issue-5/proofs/motion.gif) alongside this recommendation.

## Why this approach

| Route | Evidence and trade-off | Recommendation |
| --- | --- | --- |
| Existing LimeZu presets/recolours | Closest to the shipped look; current generator recolours selected colours, without independent person/clothing layers or masks. Existing non-commercial permission applies | Preserve as legacy choices; useful for #6, but insufficient for the requested modular creator |
| Ordinary Bumblebee layers | Exact free archive and embedded CC0 verified; native four-direction idle/run layers compose independently. Larger, rounder appearance and only one body shape | Preferred foundation, subject to final visual acceptance |
| Kettoman / schwarnhild / Pipoya free presets | Phase 2 found extra finished-character leads, with source-specific restrictions and coverage still needing archive audits; they do not establish a free modular wardrobe | Optional #6 leads, not this implementation foundation |
| Universal LPC layers | Broader modular catalogue, but 64x64 style and per-layer licences/credits would need a separate proof | Reserve alternative if Bumblebee's style is rejected; no LPC adoption |

The [shortlist](ISSUE_5_PHASE_2_SCOUTING.md) retains screenshots, primary links,
free-tier distinctions and rejected sources. Only Bumblebee received the full
archive audit and layered proof. This is not a claim that the other packs passed
the same checks.

The [creator page](https://ordinary-bumblebee.itch.io/customizable-character-pack)
was rechecked for this recommendation: it still describes a free 32x32 pack and
CC0. The [embedded notice](issue-5/bumblebee/License_CC0.txt),
[archive audit](ISSUE_5_PHASE_2_BUMBLEBEE.md) and pinned fingerprints identify the
actual files tested. Credit the creator and retain provenance. The combined
room/legacy review images also contain existing restricted-source art; their
permission does not become CC0 by association.

## What players could change

These are verified source capabilities, **not an approved launch catalogue**.
Rows include colour variants and are not all distinct shapes.

| Player control | Available artwork | Proposed first release |
| --- | --- | --- |
| Skin tone | Five palettes on one body shape | Five named/swatches choices after native-size review |
| Hair | Five styles with five colour variants each | Style and colour selectors backed by explicit compatible IDs |
| Eye colour | Four rows | Four choices, with native-size preview; confirm readability |
| Tops | 29 rows | Reviewed top variants |
| Bottoms | 14 rows | Reviewed bottom variants |
| Shoes | Ten rows | Reviewed shoe variants |
| Body build, face shape, brows, beard, marks, hats, glasses | No separate matching layers verified | No controls until suitable artwork is researched |
| Detailed face/body sliders | Not provided by this pack | Separate extended work in #63 |

Start with a reviewed catalogue, not every mathematical combination. The matrix
tested every source row and selected overlap risks, but did not visually approve
millions of looks. Preserve the Run/Front hair-row-6 discrepancy in the research;
quarantine that variant from the first production catalogue until reviewed. Do
not silently redraw it or expose source row numbers as saved public IDs.

Clothing changes must leave skin/hair/eyes untouched, and Person changes must
leave the outfit untouched. The accent ring and display name stay independent.
Offer compatible choices without gender restrictions. Launch with free choices;
appearance prices, ownership and coin deductions need a separate economy design.

```mermaid
flowchart TB
    A[Character editor in Settings] --> B[Person]
    A --> C[Clothes]
    B --> D[Skin, hair and eye colour]
    C --> E[Top, bottoms and shoes]
    D --> F[Local preview]
    E --> F
    F --> G[Save or cancel]
```

Keep the creator optional in Settings for the first release. New and existing
players can continue using a legacy character without completing an editor.
Use labelled, phone-friendly controls, a static reduced-motion preview and
explicit Save/Cancel. Selecting a thumbnail previews locally; it does not write
to the database or broadcast to the partner.

## Production architecture to build later

### 1. Save a small recipe, not a picture

A versioned recipe identifies the artwork family/version, fixed body base, skin,
hair variant, eyes, top, bottoms and shoes. Use stable catalogue IDs, not paths,
URLs or raw row coordinates. Keep separate Person and Outfit fields. Name and
accent remain existing profile fields.

The catalogue maps those IDs to exact licensed source rows, allowed combinations,
actions, content fingerprints and layout metadata. Generate matching client and
database validation data from that source of truth, with drift checks. A future
appearance revision handles concurrent saves; it is separate from the recipe
schema and artwork versions.

### 2. Prepare outside the movement loop

At build time, export only reviewed core layer variants and a versioned manifest.
At runtime, load the selected pieces and combine them asynchronously into idle
and run sheets. The layer order proven by this research is:
`body → eyes → bottoms → shoes → tops → hair`.

```mermaid
flowchart LR
    A[Validated recipe] --> B{Already prepared?}
    B -->|Yes| E[Reuse idle and run sheets]
    B -->|No| C[Load selected reviewed parts]
    C --> D[Combine once outside movement updates]
    D --> E
    E --> F[Animate with layout metadata]
```

Recommend a browser Canvas compositor behind a small preparation interface,
with one queued job at a time. **It has not been implemented or benchmarked by
this spike**: the measured compositor is offline Python. Use its deterministic
fixtures and expected outputs to test the future browser implementation. A worker
is an option only if profiling shows main-thread stalls; do not add it by default.
Never load the complete original ZIP in the app or recompose every walking frame.

Use a canonical recipe plus artwork/layout content version as the cache key.
Resolve a complete idle/run pair before switching the avatar. A monotonically
increasing request token must stop a slow earlier selection replacing a newer
one. Keep only the newest queued selection while the active job finishes or
cancels; do not accumulate work behind rapid taps. Movement continues during
preparation. Failures keep the last valid look
or the legacy fallback, with a retry message in the editor.

### 3. Give each artwork family its own layout

| Setting | Existing characters | Proposed Bumblebee adapter |
| --- | --- | --- |
| Cell | 16x32 | Native 32x32; never crop the wider hair |
| Frames per direction/action | Six | Four |
| Directions | Right, up, left, down | Same normalized order |
| Idle / run FPS | 6 / 12 | Audition 4 / 8, pending visual acceptance |
| Feet position | World x, y + 8 | Same |
| Movement | 56 world pixels/second | Same; independent of animation FPS |
| Drawing depth / collision / reach | Existing game geometry | Preserve existing rules |
| Name position | Existing offset | Recommend four pixels higher for this family, pending review |

Generalize production loading and Avatar animation selection through an explicit
family descriptor. Keep the legacy descriptor unchanged. Preserve feet, ring and
furniture depth; do not widen collision boxes because the sprite cell is wider.
Verify both families together in the real room: this research's motion lane is
not a production collision/pathfinding test.

Idle/run are the first supported actions. The source has Walk and generic
Interact, but this proof does not approve new movement modes or sit/sleep/pat/throw
poses. #21 and #61 need genuine per-family action coverage and attachment/depth
review. An unsupported pose must not freeze movement or be advertised as working.

### 4. Keep texture ownership bounded

Propose an initial ceiling of **eight resident prepared looks**, including live
avatars and previews, with at most one additional preparation in flight.
This is a starting policy to verify on phones, not a measured total-memory limit.

```mermaid
flowchart TB
    A[Eight resident look slots] --> B[Pin your current look]
    A --> C[Pin partner look when displayed]
    A --> D[Up to four visible preview looks]
    A --> E[Remaining slots: recently used looks]
    E --> F[Evict oldest unreferenced look when needed]
    F --> G[Release its animation and texture pair]
```

Reference counts must protect displayed/shared looks. Hide or recycle offscreen
previews instead of pinning a long scrolling list. Unpin on replacement, partner
departure, room teardown and editor close; cancel pending results on teardown.
If all slots are referenced, defer a preview rather than evict a live avatar.

Two native sheets use 128 KiB of base RGBA per look: eight resident looks account
for 1 MiB, with another 128 KiB for one in-flight output pair. Source-piece
decoding, temporary canvases, legacy textures, browser copies and GPU allocation
are additional. Initially decode at most the six selected core parts for one
job, share identical source requests and release unused source images after
preparation; do not introduce an unbounded second source cache. Retry/cancellation
must close or release owned temporary resources too. Measure actual browser
preparation, peak retained objects and GPU/heap where available before shipping.

### 5. Save safely and let the partner see the saved result

```mermaid
sequenceDiagram
    participant U as Player
    participant E as Editor
    participant D as Supabase
    participant P as Partner
    U->>E: Try person and clothes choices
    E->>E: Validate and preview locally
    U->>E: Save
    E->>D: Recipe and expected profile revision
    D->>D: Check owner, IDs, compatibility and revision
    D-->>E: Saved recipe and new revision
    E->>P: Presence update with saved appearance
    P->>P: Validate, prepare, then swap look
```

Propose an additive nullable profile appearance and revision, leaving
`character_key` as a valid legacy fallback. An authenticated database operation
validates IDs/versions/combinations, changes only the caller's profile and checks
the expected revision atomically. Direct writes must not bypass that validation.
No FastAPI dependency, image uploads, per-frame DB writes or purchase receipts
are needed for these free choices. On revision conflict, reload and ask the player
to retry; after a lost acknowledgement, reconcile the saved profile before
claiming failure or applying an older preview.

Presence sends only bounded, validated saved appearance data, its revision and
the legacy key. Partner/late-join/reconnect paths use the latest committed state;
movement packets do not need the full recipe on every tick. Reject stale
preparation completions and malformed presence data. Cancel never broadcasts.

## Older clients and offline behaviour

The current Settings save always includes `character_key`, even when only the
name or accent changes. Adding an appearance column without a compatibility rule
would leave two competing character selections.

Propose this explicit policy for #13:

- Existing profiles stay legacy until a player saves a modular appearance.
- A legacy `character_key` update clears modular appearance and advances its
  revision, **including a same-value key update**. A database `UPDATE OF` rule
  must cover that case; checking only `OLD <> NEW` is insufficient.
- The modular-save operation updates appearance only, retaining the fallback
  key. New clients update name/accent without including `character_key`; choosing
  a legacy character explicitly clears the appearance through the legacy path.
- Consequently, saving Settings from an old client returns that player to its
  legacy character. Document and test that intentional compatibility behaviour.
  Do not silently restore a stale modular appearance afterward.
- Unknown recipe/catalogue versions, invalid IDs or missing files render the
  fallback without rewriting the stored appearance. An older app can still use
  the legacy key; never substitute a new meaning for `char_01`–`char_04`.
- Add a versioned offline snapshot reader while retaining current v1/v2/v3
  handling. Cache the manifest and reviewed core assets needed to render saved
  looks offline, using content-versioned URLs; do not cache every combination.
  A missing asset offline falls back safely. Keep old asset versions until their
  clients/snapshots can transition safely.
- Offline is read-only: show the last saved look, disable Save and explain why.
  Do not queue appearance writes that might overwrite a newer online selection.

Roll out in order: additive validation/storage, compatible readers and versioned
assets, then enable the editor after upgrade/device acceptance. A recovery switch
should disable new modular saves without deleting saved recipes. Retain compatible
readers/assets; use the legacy fallback when rendering is unavailable. Rolling
back must not drop profile columns or reopen writes that bypass validation.

These are future design requirements, not schema or compatibility changes made
by #5. Fresh, populated-upgrade, baseline-client and offline PWA tests must prove
them before rollout.

## What the research actually measured

| Evidence | Result and meaning |
| --- | --- |
| Native composition | Eight sample looks, 16 sheets, 256 frames; 40,039 encoded PNG bytes; reproduces byte-for-byte |
| Wider matrix | 178 combinations / 5,696 core frames, covering all 87 source rows and selected overlap risks; not exhaustive visual acceptance |
| Regression suites | 26 new wardrobe art tests, 35 art tests total; 861 frontend tests and seven gate-runner tests pass in Phase 4 |
| Offline Python preparation | Seven runs, median 41.43 ms; selected source decode 10.75 MiB, 46 decoded sheets / 322 within-call reuses; not browser composition timing |
| Browser proof | Seven checks per engine, Chromium then WebKit; 48 changes without extra HTTP requests or tracked texture growth |
| Resource lifetime | 30 total textures, 16 prepared sample textures and 96 registered animation keys stayed fixed; tracked textures/animations/canvas cleared on disposal and loop stopped |
| Change to next browser frame | Desktop medians 16.55 ms / 16 ms; includes scheduling of already prepared sheets, not mobile FPS or preparation speed |
| Not measured | Production on-demand compositor/LRU, WebGL memory, total browser/GPU memory, physical iPhone/PWA experience |

See [Phase 3 visual evidence](ISSUE_5_PHASE_3_PROOFS.md) and
[Phase 4 verification](ISSUE_5_PHASE_4_VERIFICATION.md), including raw snapshots
and timing limitations. The fixed eight-look proof establishes feasibility and
cleanup, not a working production cache. No full local pre-PR gate has run on the
final issue #5 commit yet.

## Proposed implementation phases for #13

These are a later issue's milestones, not extra phases being implemented on this
research branch. Estimates are focused developer days for someone familiar with
this repo, including workstream tests; they are planning ranges, not dates.

| Phase | Deliverable and checkpoint | Estimate |
| --- | --- | --- |
| A: catalogue and contract | Accept style/controls; curate rows, stable IDs, descriptors, source exports and matching validation data. Reject/quarantine unreviewed variants | 1–2 days |
| B: preparation and ownership | Browser compositor matches golden fixtures; bounded queue/cache, sharing, cancellation, late-result protection and teardown pass stress tests | 2–3 days |
| C: room rendering | Legacy and modular descriptors coexist; self/partner, feet, labels, furniture depth and real touch/keyboard movement pass | 1–2 days |
| D: saved appearance | Owner-only atomic saves, conflict/lost-ack handling, legacy writes, presence/late join and snapshot/cache migration pass fresh/upgrade tests | 2–3 days |
| E: phone editor | Person/Clothes, accessible previews, Save/Cancel, failures and offline read-only state work without losing independent choices | 2–3 days |
| F: acceptance and rollout | Two-player browser journeys, old cached client/offline transition, repeated edits and resource cleanup; physical iPhone review and full local gate | 2–3 days |

Total: **10–16 focused developer days**, assuming the current art direction and
free catalogue are accepted. Re-estimate after A/B if browser composition,
older-client behaviour or phone profiling requires a different design. New body
art, sliders, coin commerce, action poses and extra-source licensing are excluded.
Reviewer availability, service permission and device access can add elapsed time.

```mermaid
flowchart LR
    A[A: Reviewed choices] --> B[B: Prepare and cache]
    B --> C[C: Draw in the room]
    C --> D[D: Save and sync]
    D --> E[E: Build the editor]
    E --> F[F: Test on phones and release]
```

### Issue boundaries

Issue states and scopes below were read from GitHub on 2026-11-05; all six issues
are open. No remote metadata was changed.

| Issue | Proposed responsibility |
| --- | --- |
| [#5](https://github.com/suryaansh2002/pocket-home/issues/5) | Finish this research/recommendation PR; no production creator |
| [#6](https://github.com/suryaansh2002/pocket-home/issues/6) | At least four extra named ready-made characters; preserve current picks. Prefer reusing #13's reviewed descriptor/catalogue if using Bumblebee. An earlier independent delivery needs audited legacy-compatible sources; allow roughly 1–2 days after art acceptance, otherwise re-estimate |
| [#13](https://github.com/suryaansh2002/pocket-home/issues/13) | Recommend Person + Clothes UI and the shared preparation/save/presence/offline foundation above; clarify scope before implementation |
| [#21](https://github.com/suryaansh2002/pocket-home/issues/21) | Furniture sit/sleep framework and genuine poses for each supported family; existing claims about absent sit artwork need revisiting against the Phase 1 inventory |
| [#61](https://github.com/suryaansh2002/pocket-home/issues/61) | Pet carry/return, species reactions and genuine pat/throw poses, with interruption and control safety |
| [#63](https://github.com/suryaansh2002/pocket-home/issues/63) | Extended body/face/sliders research; no dependency for the basic creator |

## Production acceptance checklist to carry into #13

- [ ] Catalogue IDs, schema/art versions, allowlists and excluded combinations
  validate consistently; reject malformed/untrusted inputs and unauthorized writes.
- [ ] Person/outfit independence, all eligible directional frames, alpha/order,
  anchors and source fingerprints pass meaningful unit/golden tests.
- [ ] Same look shares textures; rapid edits cannot install stale results; cache
  limits include pending work; resources clear on scene/editor replacement.
- [ ] All four legacy characters still render with their original cadence and IDs.
- [ ] Self/partner rendering, room changes, native touch and keyboard movement,
  furniture depth and interruption behaviour work in production scenes.
- [ ] Two players see committed changes, including late join/reconnect; cancel,
  conflicts, save failures and lost acknowledgements do not leak previews.
- [ ] Legacy Settings writes, including same-key writes, cannot leave a stale
  modular selection active; newer name/accent saves retain the modular look.
- [ ] Fresh/populated upgrades, old profile/snapshot readers, future/invalid IDs,
  missing assets and pinned older PWA bundle transitions have safe fallbacks.
- [ ] Offline saved looks load from versioned assets when available; Save is
  disabled offline; missing cached assets never block room movement.
- [ ] Phone controls, reduced motion, actual iPhone/PWA readability/cadence and
  repeated-edit performance reviewed; browser composition and resources measured.
- [ ] Guide, asset register, schema/type notes and recovery instructions updated;
  full local pre-PR gate passes on the exact clean commit. Hosted Actions stays off.

## Phase 5 verification

This phase changes seven Markdown documents only. Local validation checked 104
relative links, balanced code fences, table columns and the six design diagrams'
fences; `git diff --check` passed. Diagram rendering was not tested in a browser.
The creator page and six linked GitHub issue scopes were read again. No new
runtime tests were needed for this documentation change; the runtime results
above are explicitly the retained Phase 4 results, not a new full-gate run.
No services started, and the standalone proof port 4179 remains closed.

## Phase 5 checkpoint and remaining review

- [x] Recommend a route with rights, style/capability limits and measured evidence.
- [x] Separate supported Person/Clothes controls from missing art and advanced work.
- [x] Describe renderer, preparation/cache, validation, persistence and compatibility.
- [x] Propose the issue split, implementation milestones, estimates and final checks.
- [x] Update the research tracker, project notes and asset decision record.
- [ ] User accepts the native style/size, audition timing and higher label option.
- [ ] User accepts the #13 scope, compatibility policy and initial cache proposal.
- [ ] M5: final recommendation and implementation handoff accepted by review.
- [x] User requested the single #5 PR and approved full local gate services.
- Record final gate/publication results in the PR description and ignored
  exact-commit receipt; see the [PR handoff](ISSUE_5_PR_HANDOFF.md).

The final end product of #5 is this recommendation, source/rights evidence,
reproducible layered proofs and regression/resource results. The user has now
requested the full local gate and one PR for review of that package.
Production implementation starts in its own approved issue after research review.
