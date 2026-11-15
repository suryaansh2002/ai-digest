# Issue #7: integrate current main before review

PR: [#103](https://github.com/suryaansh2002/pocket-home/pull/103).
Branch: `feature/7-area-switcher`. Integration base: `a5f7ba8`.

The original branch's 25 stage results passed on `25ddf14`, using a remaining-only
continuation after an interruption. Main subsequently added notification history,
sell-back/default-furniture purchases, more furniture rotations, pet retrieval,
card-table games, arrival notifications, revised PWA asset caching and a resumable
gate. This note tracks verification of their combination with independent room
styles. Previous evidence remains historical, not proof of this combined tree.

## Integration decisions

- Keep one branch and update the same draft PR.
- Retain both sides of the decorating-test conflict: the anchored Round stool
  selector and the stable Edit canvas-height assertion.
- Rename the unreleased area-style migration from `0022_area_themes.sql` to
  `0026_area_themes.sql`. Preserve main's already-shipped migrations 0022–0025.
- Rehearse upgrading a populated **0025** database to **0026**, including atomic
  rollback, replay, existing furniture/room purchases and unchanged notification
  history/arrival cooldowns. Fresh installs must use unique ordered versions.
- Preserve main's arrival scheduling/cleanup, card-table launch behavior, pet
  return/reaction logic, sell-back and revisioned PWA assets alongside this
  branch's view-scoped input cleanup, canonical styles and v4 offline copies.
- Check the newly added wooden floor through the private draft and real room-style
  RPC, proving that another room and the shared wallet remain unchanged.

## Checkpoints

- [x] Read PR conversation/review threads: no reviewer findings submitted.
- [x] Merge current main and resolve the decorating-test conflict.
- [x] Assign migration 0026 and update the populated-upgrade baseline.
- [x] Run focused static/unit/build checks on the combined code: 256 frontend
  tests, 41 backend/tooling tests, lint/type/catalogue checks and production build pass.
- [x] Run current-schema style and populated-upgrade database checks.
- [x] Run affected app journeys in Chromium and WebKit sequentially.
- [x] Stop owned test services/containers and Docker Desktop.
- Final commit/push, GitHub mergeability and PR-description update are recorded
  on [PR #103](https://github.com/suryaansh2002/pocket-home/pull/103) and in the
  ignored publication receipt, avoiding a self-referential commit hash here.

## Integration results

Completed on 2026-11-12:

| Check | Result |
| --- | --- |
| Focused frontend contracts/components/simulation/cache tests | 256 passed in 20 files |
| Migration selection, resumable gate and privacy-assertion unit tests | 41 passed |
| Current combined-schema SQL suites | 20 passed |
| Real authenticated area-style cases, including wooden flooring | 19 passed |
| Populated 0025 → 0026 upgrade/rollback/replay | 1 passed; history and cooldowns preserved |
| Affected app journeys | 26 Chromium + 26 WebKit passed |
| Lint, type checking, catalogue and production/PWA build | Passed |

The browser run verifies a fingerprint of tracked non-documentation files before
and after both engines; only documentation changed afterward. Raw results are
ignored under `frontend/test-results/issue-7/main-integration/`. These are focused
integration results, not a new full-gate claim. The original full stage coverage
on `25ddf14` remains separately recorded. No blanket suite restart, dependency
upgrade, hosted migration or deployment was performed.

## Validation scope

The user requested no blanket reruns of completed tests. Recheck the integration
boundaries: migration discovery, gate resume behavior, room-style contracts,
rendering, navigation, realtime/arrival teardown, pet return, card-table launch,
sell-back and offline/PWA compatibility. Preserve the earlier receipts. Report
focused results honestly; do not relabel them as a new full-gate pass or reuse
exact-commit receipts across changed commits. No hosted migration or deployment.

## External/manual findings

- Vercel's PR preview is blocked because `aish21` is not a member of the owner's
  team. This requires account-owner action. Keep the repository private and the
  zero-cost policy; do not purchase a plan or rewrite commit identity to bypass it.
- Physical iPhone safe areas, visuals, listening and performance remain unperformed.
- Existing Windows WebKit WebGL display-buffer and offline-PCM capability limits
  remain documented in the Phase 5 handoff.

## Release order after review

The current database baseline is migrations through **0025**. Apply the whole
**0026_area_themes.sql** atomically through the established migration runner
before deploying per-room styles. Do not rerun or replace the unrelated 0022
notification-history migration. Preserve canonical styles, revisions and the
living-room bridge during recovery. Earlier phase notes used prototype number
0022; this integration note and the updated Phase 5 release order supersede it.

## Review of remaining assigned issues

The connected GitHub search returned eight open issues assigned to `aish21`,
including #7. These are the seven remaining feature issues; reviewing them does
not add their implementation to this PR or close them automatically.

| Issue | Current finding | Next design/implementation checkpoint |
| --- | --- | --- |
| [#10 More furniture facings](https://github.com/suryaansh2002/pocket-home/issues/10) | Partly delivered; #90 was folded into it. Existing kitchen views, rugs and selected armchairs already shipped. Native views for beds, other sofas, wardrobes/appliances and other groups remain. | Use the current coverage CSV and handover comments; avoid repeating adopted art or turning front-on sprites as pictures. |
| [#21 Sit/sleep interactions](https://github.com/suryaansh2002/pocket-home/issues/21) | Rotation dependency is met. Main has catalogue interaction metadata and `launchAt` for card tables. Pose art must cover all eight characters. | Extend the existing interaction path, coordinate spots with #10 and pose work with #81, then verify occupancy and disconnect cleanup. |
| [#22 Shared object states](https://github.com/suryaansh2002/pocket-home/issues/22) | Still outstanding. Does not technically require sit/sleep, but must share its interaction metadata. | Agree toggle/play metadata with #21; add authenticated persisted state, realtime/offline behavior and muted/reduced-motion effects. |
| [#13 Wardrobe](https://github.com/suryaansh2002/pocket-home/issues/13) | Still outstanding. The Bumblebee research/prepared character choices are foundations, not a saved live wardrobe editor. | Reuse #5's chosen layers and #6's descriptors; plan bounded composition, appearance persistence, partner sync and old-client/offline compatibility. |
| [#9 Garden](https://github.com/suryaansh2002/pocket-home/issues/9) | Depends on completing #7. The original always-free garden assumption needs reconciliation with the approved starter-house caps. | Set its policy/cap treatment explicitly and scout compatible free outdoor art before adding the new area type. |
| [#15 Roaming pets](https://github.com/suryaansh2002/pocket-home/issues/15) | Remains dependent on #7/#9. Current pet return/reactions do not implement area roaming. | Design shared pet-area ownership/host transfer and transition-only writes; retain carry cancellation, visibility and placement behavior. |
| [#27 Additional properties](https://github.com/suryaansh2002/pocket-home/issues/27) | Deferred larger progression feature. Existing per-house caps are a foundation, not multi-property ownership. | Separate couple identity/wallet from properties and specify atomic purchases, transfers, cache scope and migration/recovery. |

Suggested sequencing: audit the bounded #10 batches and agree #21's interaction/
pose design next; #22 can coordinate with that design without waiting for every
pose. #13 is independently ready for detailed planning. Keep #9 before #15,
and #27 after the area/ownership foundations. Older issue boilerplate referring
to migration 0009 or `test-db.sh` is historical; new work must use the current
migration sequence and TypeScript/Python runners.
