# Issue #7 — final acceptance and review handoff

> Current-main integration: [findings and checks](ISSUE_7_MAIN_INTEGRATION.md). The area-style migration is now **0026**, following main's 0025 baseline. Earlier phase evidence is historical.

Branch: `feature/7-area-switcher`. One PR targets `main` and closes #7.
The user authorized push and PR publication on 2026-11-06, and approved the full
local gate's temporary services. Phase 4 checkpoint `a585326` is pushed.

## Delivered behavior

- One shared room selection serves play, furniture Edit and Shop. Rooms is in
  the thumb dock; cards summarize confirmed styles/furnishings and current room.
- Each area stores an independent free wall/floor pair. A revisioned atomic RPC
  validates membership, the whole pair and expected revision. Living-room
  compatibility fields continue serving older clients.
- Manual choices, four coordinated looks and Copy style use one private draft.
  Try in room reuses the existing game. Apply confirms the pair; Cancel shows
  the latest confirmed data. Conflicts require explicit review and another Apply.
- Connected partner-room badges and Go there use fresh presence. Partners retain
  independent views; reconnect and remote style edits do not move either viewer.
- Room changes clear stale pet/drag input before one short, cancellable fade.
  Reduced motion switches immediately. Artwork reuses existing free assets.
- Complete v4 offline copies retain confirmed per-room styles/revisions. v1/v2/v3
  and modern fields received by older writers remain readable. Malformed modern
  data cannot replace the last good copy. Offline writes remain disabled.

## Review evidence

| Checkpoint | Evidence |
| --- | --- |
| Schema, authorization, legacy bridge, concurrency, populated upgrade/rollback/replay | [Phase 1](ISSUE_7_PHASE_1_FOUNDATION.md) |
| Shared resolver, private previews, presets/copy, stale replies and conflicts | [Phase 2](ISSUE_7_PHASE_2_STYLING.md), [screenshots](issue-7/phase-2/preview.html) |
| Thumb controls, scoped/focused dialog, cards, partner shortcuts, stable Edit viewport and fades | [Phase 3](ISSUE_7_PHASE_3_NAVIGATION.md), [screenshots](issue-7/phase-3/preview.html) |
| Mixed-version snapshots, reconnect, presence cleanup, repeated navigation/resources | [Phase 4](ISSUE_7_PHASE_4_OFFLINE_LIFECYCLE.md), [screenshots and measurements](issue-7/phase-4/preview.html) |

Historical phase counts describe their checkpoints. The authoritative final
verification is the full local receipt for the exact clean PR commit, with its
SHA, stage results and cleanup recorded in the PR description. Keep the receipt
under ignored `frontend/test-results/pre-pr/`; recording it in a tracked file
after the gate would change the verified commit.

## Synchronization with current main

Main `6d53f97` was reviewed and merged as `3d53924` before final verification.
This retains merged #6 character presets, #66's stable keyed RealtimeBridge
across Settings, and #73's nudge sending state. Four merge conflicts were resolved
by preserving both the room/style flow and main's changes. The combined App keeps
one RoomView through Room/Shop and clears previews on Settings/other-tab exits.
The formatter covers both feature sets. Fifty focused shell/navigation/settings/
realtime tests and type checking passed after resolution; the full gate follows.
That rehearsal used prototype migration 0022 after main's 0021. The subsequent
current-main integration renumbers room styles to 0026 after 0025; see the
integration note above and the current release order below.

The older Phase 4 resource reports measured four character choices. Current main
adds four more, so their absolute texture counts are historical measurements.
The final lifecycle regression compares actual before/after keys/counts at runtime
and verifies bounded resources with the integrated character set too.

The first full gate on `f211e9b` passed stages 1–9, including all 1,021 frontend
tests / 102 files and the production build, then found a pre-existing E402
import-order error in `test_wardrobe_art.py`. Its standalone modules now load
through `importlib` after the explicit script-directory setup. No lint rule is
disabled and no artwork or runtime behavior changes. Verify the art checks and
restart the entire gate on the new clean commit; the failed receipt is not
acceptance.

The next full run on `792a5d3` passed stages 1–19: 1,021 frontend tests, 200
backend tests, 38 art tests, 17 SQL suites, 176 fresh integration cases and
seven populated-upgrade cases. Chromium passed 66/70 journeys, revealing two
test-only assumptions:

- Three portrait layout cases still required Rooms above the dock, despite the
  approved Phase 3 move into it. They now require all four quiet actions to
  share the portrait row/landscape column and keep the noninteractive current
  room label visible. Exact actions, minimum 44px targets, screen/tab-bar bounds,
  non-overlap and Edit's sole primary Done action remain asserted.
- The rapid-switch stress loop could finish in a randomly ordered area other
  than the furnished room used for the baseline. It now cycles from the actual
  selected area's index for ten complete rounds, explicitly checks the final
  selection and compares the exact resource state in the same room. Counts are
  measured; no resource assertion or animation bound is relaxed.

All seven affected layout/shared/lifecycle journeys passed in Chromium and then
WebKit on separate disposable stacks (`phase-5-*-targeted.log` under ignored
test results). The full exact-clean-commit gate must run again after committing
these corrections. No production code changed for them.

Continuation on 2026-11-07: the gate on `e972be3` again passed stages 1–19 and
69/70 Chromium journeys. The remaining stress journey stopped during its style
setup because Apply was absent after a preview click. This is consistent with
starting a choice during the transient read-only metadata-refresh window. A
focused regression verifies an already-created preview survives a same-scope
refresh, while new choices remain blocked until readiness returns. It passes
with the existing production code.

The lifecycle setup now waits for expansion/readiness, and after each confirmed
Apply waits for the database-driven area GET containing its newer revision and
the completed client refresh before styling another room. This adds a realtime
confirmation boundary rather than retrying clicks or extending timeouts. All
single-click, revision, final-room, resource and error assertions stay intact.
The 24 focused style tests and type checking pass. Five Chromium stress
repetitions passed, followed by three repetitions of both WebKit shared/lifecycle
journeys (six passes). Logs are under ignored
`frontend/test-results/issue-7/phase-5-style-settlement-*`.
Commit these test-only changes and restart the full gate for the final PR SHA.

Continuation on 2026-11-11: two full runs on `e2f4d79` passed stages 1–19
and 69/70 Chromium journeys. Each failed before its affected test body because
Chromium could not load a local page/module (`ERR_NO_BUFFER_SPACE`); the failed
test differed between runs. The second run passed the prior landscape case and
all style/lifecycle cases. Both failed receipts/traces remain under ignored
`frontend/test-results/pre-pr/`; neither qualifies as acceptance.

This matches the failure class in [Chromium #572515601](https://issuetracker.google.com/issues/572515601)
and the [merged Playwright mitigation #43605](https://github.com/microsoft/playwright/pull/43605).
The installed Playwright 1.64.1 predates that fix. All three test configurations
now share a Windows-only Chromium launch backport that disables
`TcpPortRandomizationWin`. It replaces just the existing disabled-feature switch
with its full original list plus that feature; other platforms and WebKit keep
their defaults. No application behavior, OS settings, dependencies, retries or
assertions change. Remove the backport when adopting the upstream stable fix.

A real sequential-launch CDP regression compares the unmodified browser with
the mitigated launch, asserting exactly one disabled-feature switch, every
original feature plus the mitigation, and all other effective arguments
(excluding the disposable profile path) unchanged. It exercises the Windows
options even on other hosts, so a dependency upgrade cannot silently drop new
defaults. Rerun the entire gate after committing this correction.

The `bcb6b17` full run passed stages 1–19 and 69/70 Chromium journeys without
the socket error recurring. The remaining navigation proof calculated bed
coordinates immediately after its Edit click, before the reserved canvas
viewport had settled; Flip/Store consequently never appeared. It now reuses
the existing production-coordinate `canvasTile` helper, waits for the Edit
toolbar and asserts the native hit target is the canvas before the same single
tap. The helper waits for canvas/host geometry agreement and rendered frames,
not a fixed delay. Selection, layout, keyboard, partner and resource assertions
remain intact. Repeat this proof and complete browser preflight before the
next exact-clean-commit full gate. No product selection/input change is made.

Browser preflight then passed all nine Chromium navigation repetitions, all 15
standalone artwork checks per engine, six Chromium audio checks, and the two
supported Windows WebKit audio checks (four existing offline-PCM capability
skips remain explicit). WebKit app preflight passed 69/70 journeys: initial
renderer creation in the next journey after the lifecycle stress test raised
`Framebuffer status: 0` before its test body. Its trace and report are retained
under ignored `phase-5-browser-preflight/`; no error is suppressed or accepted.
The journeys after Playwright's failed-worker restart passed.

Each disposable full-app journey now owns and closes its browser process using
the public browser type/headless/channel/launch options, alongside its existing
account ownership. This prevents graphics state from earlier independent tests
being retained in a suite-long browser. All three players still share one
browser within the journey, and the repeated switches/previews/remounts still
run without restarting it. Launch failure and failed assertions still trigger
scoped account cleanup, and every JavaScript/render/resource assertion remains.
Verify the shared lifecycle/offline journeys repeatedly in both engines, then
commit and rerun the full gate. This is test isolation, not a renderer fix or a
claim that the original physical-iPhone issue is resolved.

On 2026-11-12 all 12 targeted checks passed with owned-browser isolation:
shared resync, resource lifecycle and production offline cold-start journeys,
each repeated twice in Chromium and twice in WebKit. Both offline journeys
after WebKit stress passed without framebuffer errors. The stress journey's
existing 150-second hang guard and all resource assertions remain unchanged.
The raw browser report is retained as ignored
`phase-5-browser-preflight/owned-browser-repetitions.json`; all owned services
were stopped before the next verification run. Commit these changes and run
the full exact-commit gate; targeted evidence alone does not qualify for a PR.

The full gate on `49ed853` passed stages 1–14 but fresh integration exposed
an unrelated randomized assertion defect (175/176 passed): the word answer was
`state`, matching the public JSON field name `"state"` in a raw substring
check despite its value being `{}`. The check now validates the successful
single-row response and empty public game state, then recursively inspects
decoded string values for direct, nested and embedded answer disclosure.
Seven offline regressions distinguish schema labels from leaked values.
The real integration round deterministically selects `state` through trusted
fixture SQL, preserving all secret-table/function denials, server scoring and
reward assertions. No application/game rule changes. Verify this exact case
against disposable Supabase, commit, and restart the full gate.

All seven game integration cases then passed on a disposable stack, including
the forced `state` answer and existing privacy/scoring/reward checks. All seven
new offline regressions and targeted Ruff lint/format passed. The stack was
stopped before the next full gate; no hosted data changed.

## Release order — separate operator action

1. Review and merge the PR after the local gate and human review. No hosted
   database or deployment action is performed by this handoff.
2. Back up the intended database and confirm migrations through 0025. Apply all
   of `0026_area_themes.sql` atomically using the established migration runner;
   the runner owns the transaction. Do not apply individual statements piecemeal.
3. Confirm every area has nonempty style keys/nonnegative revision and each house
   has contract version 1. Existing starter living-room styles must match the
   compatibility house fields; other existing rooms start with historic defaults.
   Confirm house identities, names, purchased rooms, receipts, furniture, poses,
   pets, photos and coins remain intact.
4. Deploy the reviewed frontend. Without the area-style migration 0026, the frontend retains the older
   living-room path; a malformed modern contract is read only until repaired.
5. Smoke-test different rooms on two accounts: private Try/Cancel, confirmed
   Apply and conflict review, Go there, transfer/flip/store/re-place, reload,
   offline cold start and reconnect. PWA updates continue prompting before reload.
6. On a physical iPhone, check safe areas, portrait/landscape/320px controls,
   keyboard/dialog focus, room changes during pending Play or drag, reduced
   motion, mute, installation/offline recovery and debug frame rate. Record
   actual device/browser/version and outcomes rather than inferring them from
   emulation.

Styles introduce no coin cost, new entitlement or new rollout toggle. Preserve
existing expansion/house/furniture rules. FastAPI is not needed for these flows.

## Recovery

- If atomic migration application fails, the transaction rolls back. Investigate
  the error and rerun the complete reviewed migration; do not bypass guards.
- After successful application/writes, preserve additive columns, styles,
  revisions, capability and living-room bridge. Never reset revisions or drop
  styles to recover an older frontend.
- Prefer correcting or suspending the room-style UI/RPC through an explicitly
  reviewed release while preserving data. Existing expansion/furniture flags
  must not be reused as a style-only suspension mechanism.
- Any trusted maintenance must lock the house before its area. Application
  writes use the authenticated RPC and expected revision; direct area writes
  must not reverse that order.
- Retain the latest confirmed offline copy on malformed/incomplete reads. v4
  is not understood by older bundles: favor an area-aware corrective client
  rather than assuming an old frontend will open every new cached copy.

## Acceptance limits and publication checkpoint

Installed Windows WebKit 1.64.1 has the independently reproduced resized-WebGL
display-buffer issue described in Phase 2. DOM controls/cards, simulations,
saved data and actual draw-buffer diagnostics are checked separately. Chromium
supplies complete room-art previews. No renderer workaround or dependency
upgrade is introduced to conceal this limitation.

Physical iPhone visual/safe-area/listening/performance outcomes are **unperformed**.
Local frame intervals do not establish the issue's mid-range-phone 60 FPS target.
Publish as a draft review PR while those device acceptance checks remain open.

- [x] M1–M4 implemented, with unit/SQL/integration/browser evidence and previews.
- [x] Push Phase 4 and synchronize reviewed current main on the same branch.
- [x] Prepare release, recovery, review evidence and explicit device limits.
- [x] Original branch stage coverage completed on `25ddf14`, across the full run
  and remaining-only continuation; original interrupted receipt retained.
- [x] All original and integration-owned services/containers and Docker Desktop stopped.
- [x] Original branch pushed and the single draft [PR #103](https://github.com/suryaansh2002/pocket-home/pull/103) opened.
- [x] Current-main conflicts and migration numbering resolved with focused
  integration checks; see [the current results](ISSUE_7_MAIN_INTEGRATION.md).

The current merge commit/push/mergeability outcome belongs in the PR description
and ignored receipt. Earlier exact-commit receipts do not qualify a changed
commit; current integration results are reported separately. No additional
feature phase is planned for this issue; human/device acceptance remains explicit.
