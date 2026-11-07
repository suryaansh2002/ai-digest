# Issue #6: character options acceptance

Branch: `feature/6-character-options`, based directly on main `982f780`.
Implementation: four complete free presets, eight choices total. No migration,
economy change, runtime wardrobe or deployment is required.

## Delivered behaviour

- Luke, Max, Chloe and Ella retain their IDs, names, URLs and pixel bytes.
- Ari, Bea, Kai and Noor use the selected prepared CC0 artwork from research
  commit `e3d177b`. That still-open research PR is not merged into this branch.
- One shared layout drives the loader, animations and static picker previews.
  Native cell sizes and cadence differ; feet, movement and furniture depth do not.
- Settings uses two phone columns and four wider-screen columns, native radios,
  keyboard selection, visible focus, full-card hit targets and explicit saving.
- Failed saves retain the draft. Unsaved choices do not change the confirmed
  identity. Unrelated edits preserve unknown future character keys.
- All eight new sheets and their notice are precached. A missing sheet renders
  Luke temporarily without replacing the saved key; a successful reload restores
  the requested character.

## Automated evidence

Offline implementation checks passed: **908 frontend tests / 96 files**, **12
art tests**, lint, typecheck, formatting and production/PWA build. Art checks
verify pinned prepared-source hashes, native frames/bounds and exact production
outputs. Avatar tests cover direction ranges/cadence, mid-movement family swaps,
feet/labels/depth, fallback and destruction. Component tests cover keyboard use,
save failure/retry, unknown keys and attribution.

Targeted actual-app browser checks are in
[`character-options.spec.ts`](../frontend/e2e/character-options.spec.ts) and
[`character-options-offline.spec.ts`](../frontend/e2e/character-options-offline.spec.ts):

1. Eight choices, phone/desktop/short-screen/landscape fit, keyboard selection,
   every new preset on both players, reconnect, movement, family swaps and a
   bounded catalogue of 16 textures / 64 animations.
2. Production cold offline navigation, saved character key, all eight sheets and
   notice cached, saving disabled and no database writes.
3. A deliberately missing run sheet, safe legacy movement, preserved saved choice
   and recovery after reload.

The first browser run exposed a small hit-target defect: visually hidden radio
inputs were covered by the artwork. The input now covers its whole card. Tests
use normal pointer/keyboard input, with no forced clicks or assertion retries
beyond the existing bounded Playwright polling.

Final targeted runs: **3 passed in Chromium and 3 passed in WebKit**, including
the added missing-sheet recovery and short-screen/landscape checks. Owned browser
servers and disposable stacks stopped after every run.

## Full-gate infrastructure correction

The first full gate passed stages 1–18: 908 frontend tests, 186 backend tests,
12 art tests, SQL, 158 fresh integration checks and 4/1/1 upgrade checks. Stage
19 failed before launching a browser because Docker could not bind a host port
that was free when allocated. The failed owned stack was stopped. Its failed
receipt remains under `frontend/test-results/pre-pr/f7d5901b6b19-20261106T015333Z/`.

Reuse the narrow, already-tested harness corrections from research commit
`e3d177b`, rather than copying its research feature or changing production code:

- Retry only a recognized startup port collision, at most three times, with a
  new owned project/ports after failed-start cleanup. Never replay test bodies,
  unrelated startup failures or failed cleanup. Ten deterministic unit cases.
- Make the test controller's owned cleanup idempotent and serialize it. Permit
  two client retries only for connection resets; unknown/unauthorized scopes
  still fail and cleanup failures are not recorded as success. Two unit cases.
- Observe pet effects on actual scene frames and remove observers on shutdown.
  Require a throw target whose actual hit target is the canvas, not an overlay.
- Make the furniture saved-copy journey perform a cold offline launch, avoiding
  WebKit errors from canceling unrelated background reads. Other journeys keep
  testing connection loss/recovery with the app open.

These are the same small test-only changes recorded in PR #68, reused after
verification exposed the startup race. Assertions and suite retry settings stay
strict. The final full gate must pass again on the new clean commit; the earlier
failed receipt is not acceptance. No production pet, database or API change is
included in this harness correction.

## Screenshots from the actual app

These are disposable demo accounts, not live player data. Settings previews are
static by design. Room screenshots show Noor and Bea on the shared floor;
offline screenshots show Ari from the production saved copy. Developer overlays
are disabled. Chromium uses a 390px phone viewport; WebKit uses iPhone 13 browser
emulation. These are not physical-device screenshots.

| View | Chromium | WebKit |
| --- | --- | --- |
| Phone picker, eight choices | [Image](issue-6/chromium/phone-character-picker.png) | [Image](issue-6/webkit/phone-character-picker.png) |
| Wider Settings picker | [Image](issue-6/chromium/desktop-character-picker.png) | [Image](issue-6/webkit/desktop-character-picker.png) |
| Two new characters in the room | [Image](issue-6/chromium/room-noor-and-bea.png) | [Image](issue-6/webkit/room-noor-and-bea.png) |
| Production offline room | [Image](issue-6/chromium/offline-ari-room.png) | [Image](issue-6/webkit/offline-ari-room.png) |

## Final delivery procedure

The user approved temporary Docker Desktop, sequential disposable stacks (at
most six containers), owned test servers and sequential browsers. No interactive
preview or hosted jobs are authorized or needed. Unit workers stay capped at two.

After targeted checks, commit this evidence and the final tree. Run
`backend/.venv/Scripts/python.exe scripts/pre_pr.py` on that clean commit. The
mandatory full-gate result, exact SHA, counts, cleanup and PR URL are recorded in
the ignored local receipt (`frontend/test-results/pre-pr/`) and PR description.
They intentionally follow this commit, so recording results does not change the
SHA that was tested. Open one PR only after all 24 stages pass; push that exact
commit. Stop all owned services and Docker Desktop afterward.

Physical iPhone touch/PWA review remains unperformed. Existing Windows WebKit
native offline PCM checks may skip under the documented renderer limitation;
this work does not change audio or claim a physical listening result. Native
artwork fit has been inspected in browser screenshots; further creator/wardrobe
editing remains #13 and detailed sliders remain #63.
