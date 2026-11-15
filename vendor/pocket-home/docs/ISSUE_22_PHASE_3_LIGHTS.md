# Issue #22, Phase 3: shared lights

**Review B approved by the user, 13 November 2026.** Phase 2 is committed and pushed as
`294f3bd`. The user requested committing/pushing Phase 3 and authorised Phase 4 on the
same issue branch, keeping token/resource use low.

[Open the screenshot gallery](issue-22/phase-3/index.html) ·
[Capture metadata and SHA256 hashes](issue-22/phase-3/captures.json) ·
[Verification summary](issue-22/phase-3/validation.json) ·
[Overall phase tracker](ISSUE_22_INTERACTIVE_OBJECTS_PLAN.md)

## What changed

All six existing lamps and the brick fireplace now have saved ON/OFF controls.
Their reviewed native front and flipped views keep the same furniture footprints.
The lamp anchors, colours and radii match the approved Phase 1 recipes. There is
no invented sideways artwork, new furniture purchase or price change this phase.

```mermaid
flowchart LR
  Tap[Tap light or Interact button] --> Save[Secure saved-state request]
  Save --> Confirm[Confirmed items store]
  Confirm --> Glow[Your glow or flames]
  Save --> Live[Partner receives Realtime update]
  Live --> Partner[Partner sees the same state]
  Confirm --> Copy[Saved offline copy]
```

The existing dock gains **Interact** when this room contains lights; its chooser
includes object controls and the existing rest choices. While seated, **Stand up**
stays immediate. **Rooms → Use objects in this room** opens the light controls
without leaving the sofa. Safe object/room sheets preserve an established pose;
incomplete seat approaches and other blocking dialogs still cancel safely.

Buttons show ON/OFF, Saving or Checking saved state, and explain unavailable
writes. A quiet existing switch cue plays only after confirmation, on the acting
phone and subject to its sound settings. Partner updates do not play it. Unknown
legacy state stays visibly unavailable; a confirmed offline copy shows its last
state and disables switching.

Each light uses two reusable Phaser graphics; the room uses one nearby-object
hint. Lamps fade over 180ms and stop redrawing when steady. The fireplace covers
the source's baked-in fire when OFF and uses a small original 4Hz flame when ON.
Reduced motion and saved-copy flames are static. Hidden/inactive views stop
updating; moving/flipping/storage updates or removes effects. No new texture,
particle emitter, audio file, dependency or animation timer is introduced.

## Implementation boundaries

- `lightObjects.ts` / `objectGeometry.ts`: explicit seven-object allowlist and
  native-view geometry, including mirrored anchors.
- `ObjectEffectsLayer.ts`: bounded rendering, transition, hint and cleanup.
- `useObjectActions.tsx` / `RoomActionSheet.tsx`: scoped confirmed writes,
  accessible state, focus/Escape handling and seated access.
- `RoomScene.ts`: explicit toggle versus sit/sleep routing; existing pet/throw
  priority and Edit selection retained. Switching never owns avatar movement.
- Existing Phase 2 data/RPC/revision/snapshot code supplies persistence and
  conflict handling. No new migration or hosted database changes this phase.
- The disposable browser fixture now has a fixed `lights` arrangement. It does
  not expose arbitrary SQL or affect live houses.

## Actual verification

| Check | Result and scope |
|---|---|
| Targeted frontend | 60 distinct passing tests across selected runs: 17 new effects/action tests and 43 affected furniture/navigation/sound tests. Initial failed selectors/old broad interaction filters were corrected; only affected subsets repeated. The final added recipe-parity test passed separately. |
| Test API fixture | 15 backend browser-control tests pass; existing Starlette/httpx deprecation warning remains. |
| Native browser | Four targeted journeys per engine, eight total, pass in Chromium and WebKit sequentially with one worker. |
| Static/build | TypeScript, changed-file ESLint/Prettier, Ruff/format, unchanged 164-row generated catalogue check and production/PWA build pass. No full pre-PR gate claimed. |
| Review captures | Seven views per engine, 14 capture pairs / 28 original PNGs, with dimensions and hashes. |

The four browser journeys cover:

1. Every lamp/fireplace OFF→ON, partner Realtime, reload persistence, unchanged
   2,000-coin wallet and phone/landscape captures.
2. Switching while seated through accessible controls and a native touch tap;
   floor tap resumes walking; Edit selection does not switch; reduced motion and
   320px controls with at least 44px targets.
3. Delayed switch response across room changes, flipped anchor movement, storage
   cleanup/reset and an outsider JWT write rejected by the real API.
4. The actual production build reopens its v5 confirmed copy cold/offline with
   writes disabled, then restores controls after reconnecting.

The first browser attempt exposed fixture/UI synchronization after arranging;
the fixture now reloads before assertions. A later delayed-route test raced its
own unroute operation; it now waits for fulfillment. Two already-passing
Chromium journeys accidentally repeated because the initial skip list used an
incorrect Windows path/separator format. This was disclosed during work; the
list is corrected to test-root-relative paths and ASCII separators, following
the [Playwright CLI test-list format](https://playwright.dev/docs/test-cli#test-list).
The final report has eight passes, zero failures/skips/flaky tests. These are
results across corrected runs, not an uninterrupted first-green run.

Four existing modern offline browser specs now expect the Phase 2 v5 writer
instead of v4; their complete older/upgrade journeys were not rerun this phase.
Historic v1-reader assertions remain unchanged. Their broader regression coverage
belongs to the remaining lifecycle/final gates; the new real v5 cold-offline
journey passed in both engines here. Phase 2 SQL receipts remain preserved.

## Review limits and cleanup

Windows WebKit page screenshots can omit WebGL. The gallery pairs each original
page screenshot with the actual game buffer, without retouching or compositing.
Development captures use Phaser's renderer; production captures read the actual
WebGL buffer and reverse row order for image orientation. Both have sampled
colour checks to reject blank art.

This is desktop Chromium/WebKit at phone sizes, not physical iPhone/PWA acceptance
or device-performance proof. Runtime captures use the fixture's default Luke
characters. Phase 1's offline proof covers all eight looks; runtime appearance
combinations, longer resource stress and broader pet/legacy lifecycle regression
remain Phase 5/6 work. No new character artwork is claimed.

All owned fixture accounts, rows and uploads were cleaned; test API/app servers,
Supabase containers and the Docker Desktop started for testing were stopped.
Unit workers were capped at two and browser engines ran sequentially. No
persistent preview, personal dotenv, paid service, CI change or hosted migration.

The gallery can be repackaged from retained ignored test outputs without starting
services: `node --import tsx scripts/build-object-gallery.ts` from `frontend`.
Targeted native checks live in `frontend/e2e/object-lights.spec.ts`; ask before
starting their temporary services in a later session.

## Checkpoint and next phase

- [x] Six lamps/fireplace integrated with confirmed shared controls and effects.
- [x] Seated use, touch movement, Edit, sharing, persistence and offline checked.
- [x] Screenshot gallery and verification limits recorded; resources stopped.
- [x] User approved Review B and authorised Phase 4.

After approval, **Phase 4** adds the approved TV, record player and piano: three
shared TV channels, three saved music choices and short local piano feedback.
Listening remains explicit on each phone, with Stop listening, no autoplay and
one bounded local music loop. New catalogue/art/audio integration and listening
lifecycle checks belong to that phase.
