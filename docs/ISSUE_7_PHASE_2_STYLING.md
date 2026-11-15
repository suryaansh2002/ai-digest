# Issue #7 Phase 2: individual room styling

Branch: `feature/7-area-switcher`. The user authorized Phase 2 and pushed Phase 1
checkpoint `d4f4bb1` on 2026-11-06. Status: **M2 complete**, with the Windows
WebKit visual limitation below. Phase 2 is a local checkpoint; no hosted data
was changed. Stop before Phase 3 until the user authorizes it.

## What the player can do

1. Open Shop, then Walls or Floors. The heading names the selected room.
2. Use Change room to open the existing room list; Room and Shop share selection.
3. Preview an individual choice or one of four free ready-made looks.
4. Copy another owned room's confirmed wall/floor pairing into this preview.
5. Try in room, then Apply style or Cancel. Only Apply shares a saved change.

The original default walls and floor are selectable too. Styling spends no coins
and copies no furniture, names or room types. Source and target remain independent.
No new artwork, database migration or entitlement is introduced in Phase 2.

```mermaid
flowchart LR
    W[Choose walls / floor] --> D[Your temporary draft]
    L[Choose a ready-made look] --> D
    C[Copy a saved room style] --> D
    D --> V[Your existing room canvas]
    V --> A[Apply: authenticated revisioned save]
    A --> S[Confirmed area store]
    S --> P[Partner and saved house]
    V --> X[Cancel: latest confirmed style]
```

## Implementation boundaries

- `areaThemeContract.ts` resolves legacy and modern room styles, preserving unknown
  keys. Tile lookup uses own properties so `constructor`/`__proto__` render safely.
- `areaStyles.ts` owns one immutable local draft, request identity and retry error.
  It captures user, house, session scope, room visit and base revision. Drafts never
  enter the area/session stores, presence or snapshot output.
- App owns lifecycle subscriptions. Actual room/session/house changes, offline,
  snapshot hydration, furniture Edit and leaving Room/Shop clear intent. Opening
  or dismissing the room list alone keeps it. Settings and unmount clear it too.
- Room and Shop retain one game through their flow. Shop disables hidden canvas
  input and rendering, retaining dimensions to prevent zero-sized WebGL targets.
  The normal room view hosts the preview controls in reserved layout space; its
  furniture-edit toolbar is not displayed at the same time.
- Apply captures the original target and sends the complete wall/floor pair with
  its revision. No optimistic style enters confirmed storage. Apply/Cancel and
  draft changes are disabled while pending; leaving the flow remains possible.
- A response for an old view can reconcile only its original room in the same
  live account/session. It cannot navigate, close another draft or play a late
  confirmation. Failed/invalid responses retain the draft for retry or Cancel.
- A partner edit pauses the override and displays the latest confirmed appearance.
  Explicit Review my preview updates its base revision; Apply is a separate action.
  Revision conflicts refresh metadata first. Cancel never restores a captured old
  style. Metadata reads and save responses cannot replace a newer style revision.
- An unavailable future choice remains saved and renders with fallback tiles.
  A ready-made look can explicitly replace the whole pair; unknown data is never
  silently rewritten by an unrelated operation.
- Older servers retain the existing living-room Use path. An explicitly malformed
  or unsupported modern capability does not fall back to that legacy write path.

## Checks and findings

User-approved services: Docker Desktop if needed, one isolated disposable Supabase
stack with Realtime (up to six containers), owned API/app servers and Chromium/
WebKit sequentially. Use disposable accounts; cap unit workers at two; stop
everything afterward. No persistent interactive preview or hosted data changes.

Initial browser verification exposed two implementation defects:

1. `display: none` made the retained Phaser parent zero-sized, producing a WebGL
   incomplete-framebuffer error. The hidden view now retains dimensions while
   input and scene rendering are disabled.
2. The Shop room-list host was nested in a clipped pixel panel, so catalogue cards
   intercepted room-list taps. It now sits outside the clipped panel and scroller.
3. Screenshot review showed preview actions scrolling away and the selected-room
   heading shrinking when a draft appeared. The preview bar now reserves space
   outside the choices scroller, and the heading cannot shrink. Browser checks
   assert that the heading, Change room, Try in room and Apply stay in view.

Subsequent successful runs cover these fixes. Failed-run logs remain under ignored
`frontend/test-results/issue-7/phase-2/`; they are not acceptance evidence.

### Passed checks and screenshot preview

- **946 frontend tests / 95 files**, including 26 new cases for draft privacy,
  actual snapshot output, atomic confirmation, retry, malformed replies, conflicts,
  explicit review, late responses, account/house/session/visit changes, offline,
  furniture editing, copied-source independence and delayed game boot.
- **13 functional browser journeys per engine**, Chromium then WebKit, covering
  styling, decoration, room purchases/selection and the six pet-touch regressions.
  Logs: `chromium-2.log` and `webkit-1.log`.
- After the preview-bar layout adjustment, all four affected styling/decoration
  journeys passed again per engine (`chromium-3.log`, `webkit-2.log`). After
  protecting the selected-room heading, all three styling journeys passed again
  per engine (`chromium-4.log`, `webkit-3.log`), including explicit viewport checks.
- One additional live render-buffer/control test passed per engine:
  `chromium-rendering.log` and `webkit-rendering.log`. This makes **14 distinct
  browser checks per engine** across the sequential runs, not a full pre-PR gate.
- Lint, typecheck, formatting, generated catalogue/guide verification and the
  production/PWA build passed. The existing large-chunk build advisory remains.
- Every browser run cleaned its disposable accounts, rows and uploads, stopped
  owned app/API processes and removed its own stack before another started.
  Docker Desktop, started for these checks, was stopped afterward. No persistent
  interactive preview is running, and no hosted migration or data change occurred.

Open the [read-only screenshot gallery](issue-7/phase-2/preview.html) directly.
Close its tab/file when finished; no process or shutdown command is needed.
The 16 PNGs match the final passing reports byte for byte, and all gallery links
were checked. The gallery uses no script, embedded app or image recomposition.
Its complete room-art screenshots are Chromium captures; WebKit's limitation
below is disclosed. The gallery HTML itself was structurally checked, not
separately rendered in another browser session.

### Windows WebKit visual limitation

Screenshot inspection found that the installed Windows WebKit build leaves the
room canvas blank after resizing, despite passing interaction/state checks. The
[upstream investigation](https://github.com/microsoft/playwright/issues/42885)
identifies a Windows WebKit display-buffer defect, with a fix assigned to the
Playwright 1.65 line. This repo currently pins 1.64.1; no dependency was changed.

The new `area-style-rendering.spec.ts` reads the actual WebGL buffer during the
game's postrender event, before normal buffer clearing. In WebKit, the initial,
preview and resized room contain 71, 61 and 51 sampled colors respectively, with
zero GL errors, no lost context and the scene visible. These counts establish
ongoing drawing, not screenshot composition or physical iPhone performance.

An independent red WebGL canvas, without Phaser or application code, reproduces
the Windows failure: its screenshot pixel changes from red to white after its
drawing buffer is resized. The [local WebKit diagnostic](issue-7/phase-2/webkit-rendering.json)
retains both the healthy game-buffer observations and this reproduction. The
Chromium comparison runs the same check. It does not force context loss, change
the production renderer, preserve its buffer or repaint screenshots.

The gallery therefore uses Chromium for complete room-art previews. WebKit Shop
screenshots can verify controls/layout; blank WebKit room captures are retained
as evidence and are not visual acceptance of the room. Physical iPhone/Safari
visual testing remains outstanding, as does final Phase 5 device acceptance.

In the [Chromium diagnostic](issue-7/phase-2/chromium-rendering.json), the game
buffer contains 84, 81 and 68 sampled colors across those states. The independent
red-canvas screenshots remain red before and after resizing on the same machine.

## Next phase

Phase 3 adds thumb-accessible navigation, room summary cards, current/live partner
markers and bounded transitions. Phase 4 expands offline v4 and repeated lifecycle/
reconnect testing. Phase 5 remains the full exact-commit gate and one issue PR.
Stop at M2 and wait for the user's instruction before implementing Phase 3.
