# Issue #7 Phase 3: finding rooms and your partner

Branch: `feature/7-area-switcher`. Phase 2 checkpoint `7ed9187` is pushed.
The user authorized Phase 3 and temporary verification services on 2026-11-06.
Status: **M3 complete** on 2026-11-06. Implementation, phase verification and
the read-only screenshot preview are ready. Stop before Phase 4 until instructed.

## Simple design

```mermaid
flowchart LR
    A[Tap Rooms near your thumb] --> L[One shared room list]
    S[Shop: Change room] --> L
    L --> C[Saved tile style + furniture icons]
    C --> E[Enter a room]
    P[Connected partner presence] --> B[Partner badge + Go there]
    B --> E
    E --> I[Select immediately and clear stale input]
    I --> F[Short visual fade on the existing canvas]
```

- Normal play has Rooms in the quiet bottom dock; the top room name is a label.
- Furniture controls reserve space below the game instead of covering floor
  tiles. On a narrow screen they wrap, with bounded scrolling when necessary;
  Done stays separate and reachable.
- Furniture Edit and private style preview have their own thumb-reachable Rooms
  control. They use the same list and selection, with no second game or inventory.
- Cards summarize confirmed walls/floor and up to three known furniture icons.
  They keep names, template/number, rename, buying, capacity and purchase recovery.
  Current selection has a visible You are here marker and accessible state.
- One intersection observer paints artwork only for visible/nearby cards. Text
  and actions remain available for the complete paginated collection.
- Partner badges require connected current presence, online live house data,
  known membership and an accessible known room. Go there revalidates presence
  at click time and changes only this player's selected room. No automatic follow.
- Reconnecting drops cached partner presence, including on foreground rebuild,
  so a newly subscribed channel cannot briefly revive an old badge.
- Selection and the existing view-epoch cleanup happen synchronously. One 160 ms
  brightening animation follows; a newer switch cancels it. Reduced motion,
  hidden/disposed views and cancellation leave the canvas at normal visibility.
- Room-list state is scoped to user, house, session, visit and visible view.
  Scope changes close stale dialogs; late results cannot reopen or alter a newer
  dialog. Opening/dismissing a list alone preserves a private style draft.

## Verification and preview

The user approved Docker Desktop if needed, one disposable Supabase/Realtime
stack (up to six containers), owned test API/app servers and Chromium/WebKit one
at a time, with disposable accounts. Unit workers remain capped at two. Stop
everything afterward; no persistent interactive preview or hosted data changes.

Open the [read-only screenshot gallery](issue-7/phase-3/preview.html) directly.
It includes phone, 320px, landscape, desktop, selected-furniture, partner and
reconnect views. No process is needed; close the tab/file when finished.
Windows WebKit's independently reproduced display-buffer limitation from Phase 2
still applies; blank resized-WebGL screenshots cannot establish room-art or
physical iPhone visual acceptance. Do not alter the production renderer to mask it.

### Findings during verification

- The reconnect badge work exposed an old foreground callback's opportunity to
  clear a newer account's live state. Channel rebuilds now verify their original
  account/house scope before changing global presence. A deterministic regression
  covers that sequence, alongside drop/foreground clearing of cached presence.
- The first WebKit browser run passed seven journeys, then found that the taller
  Edit toolbar intercepted a bottom-floor placement tap on the shorter iPhone
  viewport. The toolbar now reserves layout space below the canvas. A real-browser
  regression checks that the floor tap hits CANVAS, and geometry checks ensure the
  editing controls overlap neither the game host nor the main tabs.
- The next placement rehearsal showed that a content-sized reservation moved
  the game after placing/selecting, invalidating a follow-up tap or drag. Edit now
  reserves a fixed responsive height for the entire mode, with bounded internal
  scrolling. The same real-browser journey checks stable canvas height across
  empty, placing and placed states. The corrected targeted WebKit run passed
  all four styling/navigation/placement journeys.
- Screenshot capture waits for visible card artwork to settle after scrolling,
  rather than presenting an intersection-observer placeholder as a finished card.
- Keyboard trapping also handles Rename/Add replacing the focused button. The
  active dialog catches the next Tab even if the browser returned focus to body;
  Escape dismisses it. Both component and browser checks exercise Rename mode.
- The pet cancellation journey initially derived a floor target before the
  resized canvas/camera had rendered after Done. Its target lookup now waits
  for rendered frames, retaining the first-tap walking assertion. No retry tap,
  entity repositioning or weakened movement threshold was added.
- Purchases still select their new room. The newly scoped list closes when that
  visit changes; purchase/upgrade journeys reopen Rooms to inspect the capacity
  and room cards. Purchase protocol, limits, prices and recovery are unchanged.

Ignored logs live under `frontend/test-results/issue-7/phase-3/`. Keep failed
attempts as findings; successful checks against the final code establish M3.

### Completed checks and cleanup

- **977 frontend tests / 98 files passed**, including 31 new navigation, presence,
  lazy-artwork, dialog and transition cases. The corrected full run is recorded
  in `frontend-final.log`; workers were capped at two.
- The final keyboard-mode adjustment passed 15 focused component checks, then
  the native Rename/Tab/Escape journey in WebKit's broad run and Chromium's
  final three-journey navigation run (`chromium-5.log`).
- **22 browser checks passed per engine**, Chromium then WebKit, on separately
  owned stacks (`chromium-4.log`: 3.9 minutes; `webkit-4.log`: 7.5 minutes).
  Coverage includes individual styling/privacy/conflicts, purchases and recovery,
  205-room pagination, placement/flip/store, six pet-touch journeys, room movement,
  resize/reconnect, rendered-buffer health and the recorded v1 PWA upgrade.
- The three new browser journeys cover play/Edit/style-preview/Shop access,
  partner selection and Go there without automatic following, reconnect masking,
  320px and landscape geometry, keyboard mode changes, one retained canvas,
  stable Edit viewport, rapid switches and reduced-motion suppression.
- Lint, formatting, typecheck, generated catalogue/guide verification (163 rows)
  and the final production/PWA build passed. The pre-existing large-chunk build
  advisory remains; no dependency or production renderer was changed.
- The gallery's 24 PNGs match the final passing report attachments byte for byte.
  Its local links were checked; it contains no script, embedded app or altered
  screenshots. Actual images were visually reviewed. The gallery HTML itself was
  structurally checked without launching another browser session.
- Every run cleaned disposable accounts/rows/uploads and stopped its own API,
  app servers and stack. Stacks and browser engines ran sequentially. All owned
  containers were removed; Docker Desktop, started for these checks, was stopped.
  No persistent preview is running and no hosted data changed.

No SQL migration, new catalogue entry, price/cap change or FastAPI requirement
was added. The complete exact-commit pre-PR gate remains Phase 5, rather than a
claim about this phase checkpoint. Physical iPhone visual/performance acceptance
is still outstanding; WebKit DOM/control checks do not establish it.

Phase 4 remains the broader shared/offline v4/lifecycle checkpoint. The complete
exact-clean-commit gate and single issue PR remain Phase 5. Stop at M3.
