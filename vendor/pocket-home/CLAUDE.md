# Pocket Home: notes for Claude Code

> Current-main integration: [findings and checks](docs/ISSUE_7_MAIN_INTEGRATION.md). The area-style migration is now **0026**, after main's already-shipped 0022?0025; earlier phase results retain their original prototype numbering.

Private pixel room PWA for two people. Full spec: PROJECT_SPEC.md (follow its Section 0 working agreement).

**Issue #22 PR integration (2026-11-14):** User requested resolving draft
[PR #126](https://github.com/suryaansh2002/pocket-home/pull/126), then creating
and switching to a separate issue #9 branch from latest main. Main `bdffd50`
merged into the #22 branch; the release-notes conflict retains both the #22
unreleased section and main's welcome-home/Edit/bed notes. 150 targeted tests
across 13 files, TypeScript, ESLint, format and diff checks pass. Room-view
tests emit React act warnings. No database/browser services or full gate rerun;
the earlier broad receipts identify `f913c21`, not this combined merge head.
Keep PR draft for remaining device/intermittent-test and integration acceptance.
No hosted deployment or PR merge. Earlier Phase 6 preparation is historical.

**Current issue #22 Phase 6 handoff (2026-11-13):**
Phase 5 approved/committed/pushed `84a0c52`; main `c28a7f7` already included.
[Final handoff](docs/ISSUE_22_PHASE_6_HANDOFF.md) is prepared before the required
clean-commit full gate. User approved temporary stacks (up to six containers),
one scratch Postgres, owned API/app/art/audio servers and sequential engines;
workers two, stop owned resources afterward, keep interactive preview off.
Gate now also checks original object assets, the object upgrade/races into ignored
test-results, new source formatting and a dotenv-free public-loopback build.
28 runner regressions pass. These are PRE-RUN notes: discover the exact full
receipt under frontend/test-results/pre-pr and the final handoff/ignored
frontend/test-results/issue-22-phase-6/acceptance.json for actual gate status;
do not assume it is unrun or green based on this checkpoint. Preserve reusable
same-commit stages and document remaining-only work honestly. No paid CI/workflow
or hosted change. Physical iPhone/WebKit audio acceptance remains open; eventual
PR stays draft until accepted. PR publication not requested in this turn.
Same branch/one eventual PR. Earlier phase notes below are historical.

**Issue #22 Phase 5 checkpoint (2026-11-13):**
Phase 4 approved/committed/pushed `f46ed4d`; the user approved Phase 5 and
requested committing/pushing it and beginning Phase 6. [Lifecycle fixes/evidence](docs/ISSUE_22_PHASE_5_LIFECYCLE.md)
and [gallery](docs/issue-22/phase-5/index.html) record separate feedback/listening
scopes (music survives menu close), fixed cold default-track preparation and
unconfirmed-state cancellation. 90 distinct targeted frontend tests pass
(20 new / 70 affected), plus 15 fixture tests and 26 distinct browser journeys
(13 per engine) across selected runs. Initial 22 passed; preserve 21 unaffected
passes, then five affected/unfinished cases pass. No uninterrupted first-green
or full pre-PR gate claim. Existing SQL/security/asset/PCM evidence preserved.
All eight looks; both engines retain one canvas, 230 scene objects, 36 textures,
1765 frames and 13 one-per-event subscriptions. Final voices/loops/pending zero;
Chromium warmed cache 1,778,888 bytes below 2MiB, one audio context. Windows
WebKit has no native realtime/offline Web Audio; no playback/PCM claim there.
56 original PNGs and native counter records retained. Typecheck/lint/format,
catalogue and final PWA build pass (107 entries / 4103.02KiB); dev diagnostics
absent from production. All owned accounts/rows/uploads/services/containers and
Docker Desktop stopped, no persistent preview/hosted change/paid CI.
Phase 6 is authorised for review; PR publication not yet requested. Same branch/
one eventual PR; ask before future
services, cap unit workers at two and preserve completed results.

**Issue #22 Phase 4 checkpoint (2026-11-13):**
Phase 3 approved/committed/pushed `a5993bb`; Phase 4 implemented locally for
Review C. [Media implementation/evidence](docs/ISSUE_22_PHASE_4_MEDIA.md) records
three original purchases, three channels/tracks, explicit local listening and
short local piano notes. Same branch/one eventual PR, no hosted migration.
84 targeted frontend and 15 fixture tests pass across selected runs; eight
browser journeys pass (four per engine, seven preserved before the final one).
All owned temporary API/app services, fixture accounts/rows/uploads, containers
and Docker Desktop are stopped. 32 PNGs and sound auditions are in the local
gallery. TypeScript/lint/format, catalogue/asset/audio checks and final PWA build
pass (107 entries / 4102.67KiB); no full pre-PR gate claimed. Windows WebKit lacks native realtime/offline Web Audio: test its real
unavailable controls and visuals without claiming native sound. Phaser's unused
sound manager is now disabled to retain one app context. The user approved
Review C and requested Phase 4 commit/push plus Phase 5 implementation.
Keep resource/token usage low and ask before temporary test services.
Ask before future services and preserve passed receipts. Notes below are historical.

**Issue #22 Phase 3 checkpoint (2026-11-13):**
Phase 2 approved/committed/pushed `294f3bd`; user approved Phase 3 Review B and
requested commit/push plus Phase 4 implementation for review. [Implementation and evidence](docs/ISSUE_22_PHASE_3_LIGHTS.md)
and [real screenshot gallery](docs/issue-22/phase-3/index.html) cover six lamps,
fireplace, confirmed shared controls, seated/touch use, bounded effects/hints,
reduced motion, storage/flip and production v5 cold-offline state. 60 distinct
targeted frontend and 15 fixture tests pass across selected runs; eight browser
journeys pass (four per engine, sequential). Two Chromium journeys accidentally
repeated due to a corrected Windows skip-list path format; documented honestly.
No full gate claimed; four updated older offline specs and broader pet/lifecycle/
appearance stress remain later checks. Existing Phase 2 SQL evidence preserved.
All owned services, fixtures, containers and Docker Desktop stopped. No hosted
migration, personal dotenv, new asset/dependency, paid CI or persistent preview.
Phase 4 is authorised (TV/player/piano and explicit local listening). Ask before future services; same branch/one eventual PR; preserve
passed results and cap unit workers at two. Notes below are historical.

**Issue #22 Phase 2 checkpoint (2026-11-13):**
Phase 1 approved/committed/pushed `e7d9c74`; user authorised Phase 2 with resource/
token efficiency and one temporary Postgres container (Docker Desktop if needed).
Main `c28a7f7` merged as `68a6594` before checks. [Foundation/evidence/preview](docs/ISSUE_22_PHASE_2_FOUNDATION.md)
records migration 0027 (not hosted), secure desired-state RPC, managed independent
placement/object revisions, atomic storage/transfer OFF, media capability seed,
scoped/reconciled client mutations and confirmed-only v5 snapshots with old readers.
115 distinct targeted frontend tests pass across selected runs; no full suite
rerun. Three affected SQL suites, fresh/upgrade/rollback/replay and two-session
races pass, preserving unchanged fresh receipts by SQL fingerprint. Static checks
and dotenv-free production/PWA build pass. Local cached Node 24.22.1 avoids the
unsupported system 22.12 jsdom startup failure; no tool installation. One owned
384 MiB/one-CPU Postgres container at a time, removed; owned Docker Desktop stopped.
No Supabase/API/browser/server/hosted change or paid CI in Phase 2. The user has
now approved Phase 2, requested commit/push and authorised Phase 3. Targeted
temporary Supabase/Realtime (up to six containers), owned API/app servers and
sequential Chromium/WebKit checks/screenshots are approved; cap unit workers at
two, preserve completed checks, stop owned services and leave persistent preview
off. Prior notes below
are historical. Keep one issue branch/PR and preserve completed checks.

**Issue #22 Phase 1 checkpoint (2026-11-13):**
The user authorised Phase 1 implementation/results for approval, prioritising
token/resource efficiency. [Review notes and gallery](docs/ISSUE_22_PHASE_1_REVIEW.md)
cover 10 objects/20 front+flip views, all eight characters, six individual lamp
glows, fireplace OFF/ON, three original TV channels and three original music
loops, piano/switch cues, hints and local listening controls. Review-only outputs
are under docs/issue-22/phase-1; sources are frontend/art/interactive-objects-review.*,
scripts/export_object_review.ts and scripts/build_object_review.py. Reuses local
tools/assets, no downloads/installations. Ten distinct Node offline behaviours
pass across the initial eight and five affected/new follow-ups; source/output
reproducibility, PCM budget/levels, formatter/lint and static artwork checked.
No browser/server/Docker, speaker playback, backend/schema or production asset
change. Native browser/Phaser/iPhone review remains open. Audio totals 848,948
bytes; page about 1.3 MB, outside production/PWA. Proposed TV/player/piano prices
120/90/160 were proposed. The user has now approved Phase 1, requested commit/push
and authorised Phase 2. Keep Phase 2 focused on secure shared state, independent
revision merge and offline compatibility; ask before its temporary database tests.
Same branch/one eventual PR; ask before future services and preserve
completed checks. The planning checkpoints below are historical.

**Issue #22 planning checkpoint (2026-11-13):**
`feature/22-shared-object-interactions` starts from updated main `aa6e303`.
The user requested a branch, simple visual design/scope/phases and all open
issues regardless of assignee. See the [six-phase plan](docs/ISSUE_22_INTERACTIVE_OBJECTS_PLAN.md)
and [updated open-issue inventory](docs/OPEN_ISSUES_2026-11-13.md). The user then
approved all six small additions for #22: all six lamps, gentle transitions,
discoverability hints, clear local listening, three TV channels and three music
choices. Shared power/media has one state revision independent of placement;
listening remains local/opt-in with no autoplay. Detailed art/audio/prices still
need review. Phase 1 implementation is not yet authorised by the backlog update.
GitHub #22/#24/#107/#109 were updated; 12 new issues #110-#121 assigned to aish21.
Existing assignees on #24/#107/#109 were retained alongside aish21. See the
[suggestion register](docs/FEATURE_BACKLOG_2026-11-13.md): 27 open issues, 22 assigned
to aish21 (three shared), three only to Suryaansh, two unassigned. One issue
branch/PR; ask before services and preserve passed receipts. No runtime/schema/
assets, tests/services, hosted app data, issue closure, commit, push or PR.
Main already contains merged #21/PR #104; its older delivery notes below are
historical. GitHub #21 remains open and physical-device review is outstanding.

**Issue #21 delivery checkpoint (2026-11-12):**
All seven implementation phases are complete for review on the same
`feature/21-furniture-sit-sleep` branch. [Draft PR #104](https://github.com/suryaansh2002/pocket-home/pull/104)
targets main a5f7ba8; main `88f188b` (merged #103, per-room styles and navigation) was later merged into this branch, with the room-controls, RoomScene input guard and realtime tests reconciled. The user approved the art
and all remaining phases, then explicitly requested continuing only remaining
tests/tasks without repeating completed suites. See the
[implementation/acceptance tracker](docs/ISSUE_21_IMPLEMENTATION.md).
Code `fb7c90f` has 1,033 frontend / 237 backend / 56 art tests, SQL, 158 fresh and
six upgrade checks, 71 Chromium journeys and 71 WebKit journeys across the full
run plus one isolated gallery recheck. The original WebKit GPU fixture failure
(`Framebuffer status: 0` before UI startup) remains in the full receipt; remaining
art/audio checks and that successful recheck are recorded separately in
`frontend/test-results/pre-pr/fb7c90f7a3c2-20261112T090648Z/remaining/completion.json`.
Do not describe this as an uninterrupted green full run or rerun passed work.
Both engines pass 14 art checks; Chromium passes six audio checks, WebKit two
with four existing Windows PCM skips. Physical iPhone animation/performance
acceptance remains open, so keep the PR draft. Native WebKit renderer captures
are retained because Windows page screenshots can omit its WebGL layer.
All owned servers/containers and the Docker Desktop started for verification
were stopped. Interactive preview stayed off; CI is still disabled. Ask before
future heavy/preview services. No hosted data or workflow changes, paid CI,
second issue branch/PR, issue closure or merge was performed.

**Phase 2 checkpoint (implementation/verification complete, user now approved):**
The user instructed closing Phase 1 and completing the recommended art proof,
covering all existing styles and creating missing animations; install a plugin
only if needed. No plugin was needed/installed. Same `feature/21-furniture-sit-sleep`
branch/one eventual PR. [Phase 2](docs/ISSUE_21_PHASE_2_ART_PROOF.md) now includes
all eight looks, both families, new Bumblebee seated/lying poses, source-native
identities, 240ms entry/exit candidates, stable frame origins, reduced motion,
immediate Stand now, paired head spacing and an isolated actual Phaser proof.
At that checkpoint production remained unchanged. The user subsequently approved
review B and all remaining phases; the active entry above supersedes that pause.
Seven native-art and six choreography tests pass. The user approved temporary
Vite artwork + sequential Chromium/WebKit checks; both engines pass 672 gallery
cases, 240 actual Phaser character/item/phase cases, eight paired sofa turns/flips,
40 appearance changes without texture/child growth, reduced motion, Stand now,
phone fit and cleanup. Screenshots/receipts are in docs/issue-21/phase-2/{engine}.
WebKit's routed Phaser blob images exposed an overly strict test guard; allow
only owned-origin blobs. Resume flag --engine=webkit avoided redoing Chromium.
No production loader change was made. Both browsers/server stopped; no Docker,
backend, dotenv, audio, persistent preview, paid tool or extension install.
Ask again before future services. Keep visual review separate from test passes.
The existing audit/rotation checkpoints below are historical and remain intact.

**Issue #21 Phase 1 + expanded visual proof checkpoint (2026-11-12):**
`feature/21-furniture-sit-sleep`, created directly from updated main `a5f7ba8`.
The user requested simple design diagrams, implementation phases and substantial
artwork/animation review. [Sit/sleep plan](docs/ISSUE_21_SIT_SLEEP_PLAN.md) proposes
seven phases: audit/storyboard, two-family visual proof, complete art/spot model,
local interaction loop, shared poses/seat coordination, phone polish/stress and
final acceptance/one PR. Review small samples before expanding to all eight looks.
Preserve card-table and pet input behavior. Sitting-named raw art exists but is
unverified against shipped looks; do not assume every pose must be generated.
Avatar's idle/run update and floor recovery must not overwrite valid poses.
Temporary occupancy needs coordination, stale-message cancellation and explicit
client-only consistency limits; no pose database is proposed. #10/#13/#81 are
coordination boundaries, not extra implementation scope. This base does not
contain unmerged #7 work; integrate it later from main. Keep all phases and art
on this issue branch with one PR, per the user's workflow. The user approved the
plan and Phase 1 and wants missing poses drawn in the existing character styles.
[Phase 1 audit](docs/ISSUE_21_PHASE_1_AUDIT.md) records eight looks, 26 furniture
candidates and 84 views including flips; six pieces are two-person candidates,
not approved capacity metadata. Three LimeZu sitting variants produce 144 review
cells with existing recolours; eight shipped idle/run sheets match pixel for pixel.
Crucially sit/sit2 use 32x32 cells and sit3 16x32, not the standing layout.
Bumblebee's eight actions/four body facings have no dedicated Sit/Sleep action.
Offline HTML/source playback, contact sheets, storyboard and Luke/Ari transparent
drawing starters are under docs/issue-21/phase-1; they are not production assets
or completed hand-drawn poses. Follow the drawing guide; copy starters into
art/original/character-poses before editing generated outputs. The user then asked
to preview every furniture rotation/flip, restrict actions to logical seats/beds,
and support both partners on larger pieces. [Expanded review](docs/ISSUE_21_ROTATION_REVIEW.md)
partially advances the visual proof: 84 classified views, 76 candidates, 8 blocked
quarter-turned armchair views; 4 LimeZu looks/source sitting loops and 16 new
pixel-recipe lying-body candidate frames, not approved production art. Explicit
default-deny per-item/view rules and separate A/B anchors are review metadata.
Never infer Sit from price/name/footprint or merely from decorating rotation.
Shared larger sofas/beds require independent reservations in later production work.
Bumblebee, entry/exit, labels/rings, actual renderer/input/network integration and
visual approvals remain unfinished; do not mark Phase 2 complete. User-approved
Chromium/WebKit local-file checks ran sequentially: 336 character/view draw checks
per engine, independent A/B, disabled/single spots, playback, reduced motion,
pagehide cleanup, phone fit and screenshots passed; both browsers closed. Six
policy unit checks pass. No server/Docker/extension install or persistent preview.
Ask before future heavy/preview processes; retain zero-cost/no-hosted-Actions policy.

**Active issue #7 (Phase 5 acceptance/PR authorized, 2026-11-06):** `feature/7-area-switcher`,
created directly from updated main `982f780`. The user requested a branch and
simple phased architecture: [design/tracker](docs/ISSUE_7_AREA_SWITCHER_PLAN.md).
#1 already shipped switching, furniture transfers, per-device selection, area
presence and complete offline rooms. Reuse that foundation. Propose independent
saved room styles, a shared resolver and thumb-accessible navigation/Shop targeting.
The user requested additional features on 2026-11-06. The proposed scope now adds
room preview cards, current partner-room badges/Go there, local style preview
with Apply/Cancel, four coordinated looks from existing pairings, Copy style,
and bounded room-change fades using existing sound/reduced-motion preferences.
Drafts never enter confirmed stores, realtime or offline snapshots; cancellation
restores the latest confirmed style. The user authorized Phase 1 implementation
and a results preview afterward. [Foundation notes](docs/ISSUE_7_PHASE_1_FOUNDATION.md)
record migration 0022, the authenticated revisioned RPC/living-room bridge,
compatibility/draft contracts, findings and the confirmed data-results preview.
Five phases cover data/legacy compatibility, styling, navigation, shared/offline/
lifecycle checks and final acceptance/PR. The canonical area-style bridge and v4
snapshot proposal guide later phases; Phase 1 does not wire new screens or a v4
writer yet. Offline checks pass: 920 frontend tests / 94 files (27 new contract
cases), 29 backend tooling/safety checks, lint/typecheck/format and production build.
The user approved Phase 1 temporary database tests: Docker Desktop if needed,
fresh/populated-upgrade Supabase stacks one at a time (up to five containers),
then one scratch Postgres container. Stop everything afterward. No app/browser/
interactive preview launch is requested. The read-only preview must be generated from actual disposable
database results after verification, not invented data. Verification passed:
176 fresh integration tests (18 new), one populated-upgrade/rollback/replay
test and all 17 scratch SQL suites. The upgrade rehearsal found and verified
the deferred-trigger timing fix in 0022. All owned containers were removed and
Docker Desktop stopped; no app server/browser was started. Open the static
`docs/issue-7/phase-1/preview.html` directly; its sanitized data comes from the
final fresh run. The user then authorized Phase 1 push and Phase 2 implementation;
`d4f4bb1` is pushed. Phase 2 adds the shared resolver, private styling flow,
selected-room Shop target, four ready-made looks and Copy style. The user
approved temporary disposable Supabase/Realtime, owned API/app servers and
sequential Chromium/WebKit screenshot checks; stop everything afterward.
[Phase 2 notes](docs/ISSUE_7_PHASE_2_STYLING.md) track results and preview evidence.
Passed: 946 frontend tests (26 new), lint/typecheck/format/catalogue/build,
13 functional journeys plus one render-buffer/control check per engine.
Affected styling journeys passed again after final layout fixes. All owned
services and Docker Desktop stopped. Open `docs/issue-7/phase-2/preview.html`
directly for actual screenshots. Windows WebKit's installed 1.64.1 build has
the upstream #42885 resized-WebGL display-buffer bug: a dependency-free control
reproduces it locally while the game buffer keeps drawing. Chromium supplies
complete room-art screenshots; WebKit controls/layout and functional results
are separate from physical iPhone visual acceptance, still outstanding.
The user then authorized Phase 2 push and Phase 3 implementation. `7ed9187` is
pushed. [Phase 3 notes](docs/ISSUE_7_PHASE_3_NAVIGATION.md) track thumb controls,
confirmed room cards, guarded live partner badges/Go there and one bounded fade.
One room-list owner serves play/Edit/style preview; account/house/session/visit/
hidden-view changes close its dialog and ignore old replies. Keyboard focus is
contained and restored. The user approved temporary Supabase/Realtime (up to six
containers), owned app/API processes and sequential Chromium/WebKit screenshots;
stop everything afterward and keep unit workers capped at two. No hosted SQL or
persistent interactive preview. Do not start Phase 4 without instruction.
M3 passed: 977 frontend tests / 98 files (31 new), 22 browser checks per engine,
final keyboard-mode checks, lint/typecheck/format/catalogue and production/PWA
build. WebKit placement testing caught a taller Edit toolbar intercepting floor
taps, then content-driven resize moving the room after placement. Edit now
reserves stable responsive space outside the canvas; browser checks verify real
canvas hits, stable geometry and non-overlapping controls. Pet floor-target
queries wait for rendered frames after Done and retain the first-tap assertion.
All owned services and Docker Desktop stopped. The 24-image read-only preview is
`docs/issue-7/phase-3/preview.html`; Windows WebKit's known display-buffer issue
is disclosed and full room-art captures use Chromium. No hosted data changed.
Keep physical iPhone acceptance outstanding. The user authorized Phase 3 push
and Phase 4 implementation with a preview; `bc3590a` is pushed. See
[Phase 4 evidence](docs/ISSUE_7_PHASE_4_OFFLINE_LIFECYCLE.md). The writer uses v4
for complete modern styles and v3 only on explicitly historical servers; readers
retain v1/v2/v3 compatibility, including modern fields received by old writers.
Malformed modern metadata fails readiness without replacing confirmed rows/cache.
A v1 migrated-server projection and obsolete-account realtime teardown are fixed.
M4 passes: 1,005 frontend tests / 99 files (28 new), 23 distinct browser journeys
per engine across selected runs, three sequential WebKit artwork repetitions,
final lint/typecheck/format/catalogue checks and production/PWA build. The user
approved one disposable Supabase/Realtime stack at a time (up to six containers),
owned API/app servers and sequential Chromium/WebKit. All owned services,
containers and Docker Desktop are now stopped; no persistent preview was started.
The older production artwork test now waits for settled canvas geometry, live
expansion readiness and the exact confirmed cached pose before reload, retaining
strict first-click/flip/write/error assertions. Quiesce realtime only after the
complete live copy for its offline cold start, not before online initial loading.
Final review also regressed own cached-presence cleanup on sign-out/saved-copy
hydration; the identity-based teardown remains idempotent and protects newer
accounts. The 22 actual PNGs and raw before/after resource measurements are in
`docs/issue-7/phase-4/preview.html`. Both engines keep one canvas, 192 tiles,
25 textures and 201 objects through 72 switches/eight preview cycles; three
remounts pass. Local frame samples do not establish physical iPhone performance.
The user authorized push and PR publication, and approved full temporary pre-PR
services: Docker Desktop if needed, database stacks sequentially (up to six
containers), scratch Postgres, owned API/app/art/audio servers and sequential
Chromium/WebKit; cap unit workers at two and stop everything afterward. Phase 4
`a585326` is pushed. Reviewed main `6d53f97` is merged as `3d53924`, retaining #6,
#66 and #73 alongside this branch's styles/retained RoomView. Fifty focused
shell/navigation/settings/realtime tests and type checking passed after conflict
resolution. [Final handoff](docs/ISSUE_7_PHASE_5_ACCEPTANCE.md) prepares release/
recovery and explicit device limits. Commit this handoff before the full gate.
Record exact SHA/results/cleanup and the single draft PR URL in its description
and ignored receipt; do not change tracked files after verifying the commit.
Physical iPhone acceptance remains outstanding. No hosted release is authorized.
The eventual full gate now has 25 stages, including the separate theme upgrade.
Keep one branch/PR and the standing exact-clean-commit full local gate.
Main advanced: reviewed #68 merged as `ccb9560`; synchronize it into this branch
as `9f65e49` before Phase 1 code. Preserve the latest port-race harness fix.
No unmerged #6 work is imported. #13's research dependency has now landed.

**Previous issue #6 (merged in PR #72; historical handoff):**
`feature/6-character-options`, created directly from updated main `982f780` on
2026-11-06. The user authorized a new branch and phased design, recorded in
[the character options plan](docs/ISSUE_6_CHARACTER_OPTIONS_PLAN.md). Recommend
four prepared Bumblebee presets for eight total choices. Keep the four existing IDs/assets;
use one shared artwork description for loader, Avatar and Settings icons,
then enable the responsive picker only when all consumers support both layouts.
Keep profile/presence/offline character keys; no new schema or runtime wardrobe
composer. #13 owns the editor, #63 advanced sliders. PR #68 / #5 research was
merged during review; reuse the selected eight prepared PNGs and original licence from
`e3d177b`, with pinned provenance.
The plan was narrowed after the user's overlap question: #5 already contains
the prepared looks, art exporter/tests and proofs. Reuse them. Four #6 phases
cover selection/mapping, production renderer integration, picker/save behaviour
and final acceptance/PR; do not repeat source scouting or the research spike.
The user authorized completing all four phases, tests, screenshots and one PR
in a single run on 2026-11-06. No further phase approval pauses are needed.
The user approved temporary tests/screenshots on 2026-11-06: Docker Desktop if
needed, sequential disposable stacks (up to six containers), owned test servers
and Chromium/WebKit one at a time. Stop everything afterward; leave the
interactive preview off. Unit workers remain capped at two.
The source packager verifies exact copied bytes/frame bounds; it does not repeat
the research compositor. `npm run art:characters` / `-- --check` uses the pinned
art environment. All 908 frontend tests and 12 art tests passed during implementation.
Targeted actual-app acceptance passed all three journeys in each browser,
including missing-sheet recovery, phone/desktop/landscape/short-screen fit,
partner/reconnect and production offline reopening. Full-card native radio hit
targets fixed an interception found by the first browser run. Screenshots and
review limits are in [acceptance evidence](docs/ISSUE_6_ACCEPTANCE.md).
The final clean-commit full gate, service cleanup and PR receipt follow this
evidence commit and are recorded in the ignored gate receipt / PR description.
First gate `f7d5901`: stages 1–18 passed, including 186 backend / 158 fresh /
4+1+1 upgrade checks; browser startup then hit a Docker host-port race. Reuse
the narrow existing #68 test-harness fixes (bounded cleaned startup retries,
idempotent scoped cleanup, frame-based pet observation/uncovered throw targets,
cold offline furniture launch) plus their 12 backend regressions. See acceptance
notes. No production pet/API change; rerun the whole gate on the new clean SHA.

**Previous issue #5 (merged in PR #68; historical handoff):** `feature/5-wardrobe-sprite-research`, created
directly from latest main `cedf647` on 2026-11-05. The user authorized branch
creation and a phased design plan, recorded in
[the character creator and wardrobe plan](docs/ISSUE_5_WARDROBE_SPRITE_PLAN.md).
The user expanded planning to body/skin/face/hair/details as well as outfits,
inspired by Sims/Skyrim; start with readable pixel-art presets and investigate
artwork feasibility rather than promising continuous sculpting sliders.
This is a research/proof issue: compare safe recolouring/presets with verified
free layered artwork before choosing an approach. Keep current character IDs,
shipped sheets, picker, profile/presence and offline behaviour intact. Production
wardrobe work belongs to #13; extra presets coordinate with #6. Phase 5 must
propose whether creator implementation expands #13 or needs a separate follow-up;
no production implementation is implied. Detailed face/body sliders are deferred
to [#63](https://github.com/suryaansh2002/pocket-home/issues/63), created at the
user's request. [Phase 1 evidence](docs/ISSUE_5_PHASE_1_BASELINE.md) records eight
shipped sheets, 192 frames, 33 source PNGs, references and the capability map.
Source sitting/phone sheets exist; their interaction compatibility is unverified.
User visual acceptance is pending after Escape interrupted VS Code review.
The user authorized checkpoint commit/push and Phase 2 free-set scouting.
[Scouting](docs/ISSUE_5_PHASE_2_SCOUTING.md) led to the user's Ordinary Bumblebee
selection and explicit Phase 2 authorization. The
[archive audit](docs/ISSUE_5_PHASE_2_BUMBLEBEE.md) verifies embedded CC0, 188 PNGs,
five body palettes, 25 hair/four eye rows and 53 clothing rows. Core idle/walk/run
have 4,128 nonempty cells, four frames per direction and 32x32 cells. Hair spans
20 pixels: no forced 16-pixel crop. One body shape only; optional Hurt/Sword
transparent cells and a Sword filename need review. Native timing is unspecified.
The user authorized Phase 3 and temporary rendering checks after correcting an
initial offline-only reply. [Phase 3 evidence](docs/ISSUE_5_PHASE_3_PROOFS.md)
records eight looks, 16 prepared sheets/256 frames, identity/outfit independence,
native/picker/room comparisons, and four passing Chromium plus four WebKit checks.
All owned browsers/Vite servers stopped; no Docker/backend/interactive preview.
The separate prototype is `frontend/art/wardrobe-spike/`; production Avatar and
FurnitureLayer supply reference/room rendering. Current character IDs/assets and
profile/presence/offline behaviour remain unchanged. M3 visual acceptance of size,
timing and name-spacing alternative is pending. The user authorized Phase 4 and
Phase 3 push; `2a7705f` is pushed. [Phase 4](docs/ISSUE_5_PHASE_4_VERIFICATION.md)
records 26 new wardrobe regressions (35 total art tests), 861 passing frontend
tests, seven gate-runner checks, unchanged proof bytes and a 178-case / 5,696-frame
source/composition matrix. Offline preparation median is 41.43 ms in one local
run, not an iPhone result. The user approved Phase 4 temporary browser checks:
seven pass per engine, Chromium then WebKit. Across 48 appearance changes the
tracked texture set stayed bounded without new image requests; disposal cleared
tracked textures/animations/canvas and stopped the loop. Evidence is retained in
`docs/issue-5/phase-4/`. Owned browser jobs/Vite servers stopped; no persistent
preview was started. The user authorized Phase 5 after those results.
[Phase 5 recommendation](docs/ISSUE_5_PHASE_5_RECOMMENDATION.md) proposes Bumblebee
layers, independent Person/Clothes controls and one shared implementation in #13.
It records stable/versioned IDs, native-layout descriptors, an unimplemented
browser compositor and bounded cache policy, owner-validated atomic saves,
legacy same-key write handling, presence/offline migration and 10–16 focused-day
planning estimates. Existing character choices remain available; no production
schema/UI/assets or GitHub issue metadata changed. #63 retains advanced sliders;
#21/#61 need separate pose artwork review. M5 and final size/timing/label choices
remain open. All five research phases have artifacts. The user requested the
single #5 PR and approved full temporary pre-PR services. The
[handoff](docs/ISSUE_5_PR_HANDOFF.md) records scope and remaining production
decisions; final gate SHA/results, service cleanup and PR URL belong in the
ignored exact-commit receipt and PR body to avoid changing the verified commit.
The first full gate on `540fa16` passed non-browser/Chromium stages, then failed
two existing WebKit journeys. Handoff notes describe two test-only synchronization
fixes: frame-based pet observation and cached-sofa offline launch after unloading
the live document. Preserve strict error/state assertions, no retries/skips or
production changes. Eight targeted WebKit checks passed (four journeys repeated
twice), with fixture/service cleanup. The final clean-commit full gate must
still pass before publishing.
The next full run on `1d6a1a2` hit a host-port collision before the populated-house
upgrade test body. The disposable fixture now retries only that startup bind
error after cleanup, using a fresh owned project/ports, at most three attempts.
Ten unit checks cover cleanup, bounded retries and no retry of tests/teardown or
other errors. Production app, migrations and hosted workflows stay unchanged;
the final exact-commit full gate is still required.
The full run on `1be3152` passed those paths but the existing throw journey chose
a walkable point near the overlaid Cancel control. It now selects uncovered
canvas and asserts the native DOM hit target before clicking, retaining both
players' ball/catch assertions. Repeat targeted pet journeys and the full gate
on the final clean commit; no product input change or forced click is added.
Further repeated pet checks found an actual pre-existing application defect:
`stepPet()` clears a pat's play timer when an existing walking path is processed
first. A deterministic unit regression reproduces it. The user approved the
minimal application fix: prioritize the short reaction, retaining and then
resuming the path, after blocked-tile recovery. All 21 pet unit tests pass,
including the previously failing regression; TypeScript/lint/format pass. Keep
ball-chase cancellation and character movement intact. Repeat pet journeys and
the full local gate on the final commit; do not skip assertions or publish a
failed gate as passed. All nine targeted pet journeys then passed, three cases
repeated three times. Main subsequently advanced to `11dba6f`, merging #62 with
the same simulation correction and regression. Keep upstream's implementation
and unit test, preserve its catch-sparkle assertions, and retain the frame
observer and visible-canvas input guard. The final full gate must verify this
combined main-based branch. Older phase counts are historical, not new results.
Ask before future heavy/preview services. Pet bugfix/animation work is now
inherited through merged PR #62; this research PR must not duplicate that work.
The first merged full run (`6677fd3`) hit ECONNRESET on test-scope cleanup after
the feeding journey. The test-only API now records successful owned cleanup and
serializes deletion; unknown IDs/auth failures remain rejected and failed
cleanup is not marked complete. Two unit regressions pass. Only the cleanup
DELETE gets two connection-reset retries (not HTTP-status or test retries), with
its strict success assertion retained. Full exact-commit verification remains
required before opening the single research PR.

**Previous bugfix #60 (merged in PR #62; historical handoff):** `bugfix/60-pet-play-movement`, created from main `cedf647`.
The user authorized fixing the confirmed Play/throw input leak and related defects
on 2026-11-05. [Findings/tracker](docs/ISSUE_60_PET_PLAY_MOVEMENT.md) distinguishes
the reproduced cross-room throw from the original persistent physical iPhone
freeze, which remains unconfirmed. Local input is scoped by view epoch; preserve
hidden living-room pet simulation and valid partner events. Original pixel ball,
bounded transient hearts and mobile-touch regressions are part of this fix.
The user approved one temporary disposable Supabase stack (up to six containers)
and owned API/app servers with Chromium/WebKit sequentially, unit workers capped
at two; stop all owned services afterward, no interactive preview. No PR/push or
hosted activation is authorized by the bugfix request. The standing local full
gate requirement below still applies before any later PR.
Previous bugfix checkpoint `471153f`: 878 frontend tests and all 26 targeted browser journeys
(13 per engine) pass, along with lint/typecheck/format/build. All owned services
and Docker Desktop are stopped; ask before future heavy services. Physical
iPhone acceptance is unperformed; do not claim the persistent freeze resolved.

**Animation follow-up (approved 2026-11-05):** Same #60 branch; six small effects
are tracked in [animation polish](docs/ISSUE_60_ANIMATION_POLISH.md). Larger
return/carry behaviour, species-specific frames and character pat/throw poses
are separately scoped in issue #61. Reuse existing artwork, keep input cleanup
immediate, and only celebrate confirmed feeding within its current details
sheet lifetime. The user approved temporary disposable Supabase/API/app services
and sequential Chromium/WebKit verification for this follow-up, unit workers
capped at two; stop everything afterward and leave the interactive preview off.
Animation acceptance: 886 frontend tests / 92 files and 30 browser checks
(15 per engine) pass, with lint/typecheck/format/build. All owned services and
Docker Desktop are stopped. See the polish tracker for screenshots and limits.

**Previous issue #3 (merged; historical Phase 6 handoff):** Same `feature/3-furniture-rotation` branch. Phase 5 `0262334` is pushed; main `8890368` merged as `8a0f565`. [Phase 6 acceptance](docs/ISSUE_3_PHASE_6_ACCEPTANCE.md) documents the portable full local gate and committed-save/lost-ack regression. Run `scripts/pre-pr.sh` (PowerShell: `backend\.venv\Scripts\python.exe scripts/pre_pr.py`) on a clean committed tree, with permission for temporary services. Fresh and upgrade stacks and browser engines are sequential; unit workers capped at two. Keep audio/generated checks and the explicit Windows WebKit PCM limitation. Exact SHA/counts/results belong in the ignored gate receipt and PR description. Physical phone/listening gaps are unperformed; use draft review status until accepted. One branch/PR, no hosted activation, workflow changes or interactive preview. User approved temporary Phase 6 verification; stop every owned service afterward.

**Previous issue #2 (merged):** [PR #49](https://github.com/suryaansh2002/pocket-home/pull/49) is merged into this branch's main baseline (merge `480c822`). Its 113 additions, prepared atlas/two original-sheet references, credits, final economy-aligned prices and tests are now existing behaviour. Preserve item IDs, prices, starters and house rules during #3. [Art plan](docs/ISSUE_2_ROOM_ART_PLAN.md), [Phase 4 evidence](docs/ISSUE_2_PHASE_4_ACCEPTANCE.md) and [handoff](docs/ISSUE_2_PR_HANDOFF.md) retain their historical results. A merge does not establish unrecorded hosted enablement or physical-device outcomes. Source recipes remain under `frontend/art/`; ignored raw packs stay in `art/raw/`.

**NO hosted CI (standing rule, set by the user on 2026-11-04):** GitHub Actions is switched off for this repo because the free minutes ran out and overage costs money. Never re-enable it, add or edit workflows, or rely on "CI will check it". Never add anything that spends money (paid Actions, runners, hosted services) without asking first. Before opening any PR, run `scripts/pre-pr.sh` (all suites, needs Docker; `--fast` is not enough) and see it pass on the exact commit, then say so in the PR description. Run the Docker suites one at a time and stop every service afterwards. Do not wait on or mention CI checks; do not merge on a "CI green" basis.

**Stack:** Vite + React + TS (strict), Tailwind v4, Phaser 3 (pinned to v3 per spec), Zustand, Supabase, vite-plugin-pwa; FastAPI package in `backend/pocket_home` (env vars prefixed `POCKET_`; co-hosted at `/pocket` inside the user's `ai-digest` Render service via git subtree, see README Deployment).
**Layout:** `frontend/` (React app: `src/app`, `src/ui`, `src/features/*`, `src/game` Phaser, `src/data`, `src/lib`), `backend/` (`app` FastAPI, `supabase/` migrations + SQL tests), `docs/`, `art/raw/` (git-ignored).
**Commands:** in `frontend/`: `npm run dev | lint | typecheck | test | build | test:db`; in `backend/`: `.venv/bin/uvicorn pocket_home.main:app --reload`, `.venv/bin/pytest`, `.venv/bin/ruff check .`. Secrets: `frontend/.env.local`, `backend/.env`, `.env.admin` (Supabase access token, repo root); all git-ignored.
**Conventions:** colours via CSS tokens only; inputs >= 16px; no secrets in git; core features must work without FastAPI.

**House/area design:** [docs/ISSUE_1_HOUSE_AREAS_PLAN.md](docs/ISSUE_1_HOUSE_AREAS_PLAN.md) records the approved issue #1 architecture: one starter house type, four free rooms, versioned total/per-template caps, repeatable templates/custom names, increasing expansion prices and atomic receipts. Starter-cottage limits are six rooms total, living 1, kitchen 1, bedroom 3, bathroom 2 (starters included); 200-base Fibonacci prices are approved (200, 400, 600, 1,000, 1,600). User authorized the plan commit/push and Phase 1 on 2026-11-01. Additional property purchases are tracked separately in [#27](https://github.com/suryaansh2002/pocket-home/issues/27). Check phase checkpoints before proceeding.

**Testing:** commands and conventions are in [docs/TESTING.md](docs/TESTING.md), phase status in [docs/TESTING_PHASES.md](docs/TESTING_PHASES.md), and known defects in [docs/TESTING_DEFECTS.md](docs/TESTING_DEFECTS.md). Open defects are executed as expected failures (`it.fails` / strict `xfail`); remove the marker when the defect is fixed. Node is pinned in `.nvmrc`; Vitest has isolated Node and jsdom projects, with React Testing Library cleanup for component tests; backend test dependencies are in `backend/requirements-test.txt` and `backend/requirements-integration.txt`. `npm run test:db` and the backend integration suite (`backend/pytest-integration.ini`) need Docker; the integration suite runs its own disposable local Supabase and never touches a hosted or unrelated project. Frontend coverage (`npm run test:coverage`) is a baseline, not a gate: there is no minimum, but every test must pass. Keep parser regressions in a bounded child process to contain future loops; component navigation tests use the actual guide without line-ending mocks. All tracked defects currently have ordinary passing regressions; see the defect register for fixes. `npm run e2e` owns disposable Supabase (including Realtime), development/production app servers and per-test accounts; install the browsers and Python integration dependencies first. It must never read personal dotenv files or reuse live services. Browser expected failures use Playwright `test.fail` after prerequisite checks. Physical iPhone/push checks are in [docs/TESTING_DEVICE_CHECKLIST.md](docs/TESTING_DEVICE_CHECKLIST.md). Ask the user before application fixes or publication unless already authorized. Testing phases are distinct from the product phases below.

**Issue #1 checkpoint:** Phase 4 implementation/local acceptance complete on `feature/1-house-areas`: 350 frontend tests / 45 files, 105 backend unit tests (100% application coverage), 96 fresh + five populated-upgrade/baseline integration checks, eleven migrations/six SQL suites, static checks and production/PWA build pass. Each browser has 21 distinct passing journeys across full/targeted runs, including the actual pinned baseline bundle and its offline PWA/v1-to-v2 transition. See [acceptance evidence](docs/ISSUE_1_PHASE_4_ACCEPTANCE.md), [prepared PR](docs/ISSUE_1_PR.md) and [release checklist](docs/ISSUE_1_RELEASE_CHECKLIST.md). Phase 4 opened [draft PR #34](https://github.com/suryaansh2002/pocket-home/pull/34) from the same branch; six green CI jobs on its current head are required for M4. Main `1e6f20a` is contained; migration 0011 remains available on main. The user authorized Phase 4 and sequential temporary testing; all owned services were stopped and cleanup verified. Stop before Phase 5: reviewer approval, merge, hosted SQL and house enablement remain separate. Expansion defaults off. After paid rooms exist, keep the legacy-write block and recover only to an area-aware client; pause template availability rather than reopening legacy writes. Ask before future resource-heavy processes; interactive preview remains deferred and requires launch approval. Physical-device outcomes remain unperformed.
**Current phase:** Phases 0 to 7 are built and deployed (frontend on Vercel; the FastAPI package is co-hosted at `/pocket` inside the user's `ai-digest` Render service, see README Deployment). Phase 6: settings (avatar picker, sound ON by default + toggle, motion override, in-app guide from docs/GUIDE.md, offline saved copy + disabled actions, error boundary, loading skeleton, ?debug=1 overlay, contrast tokens). Phase 7: push via FastAPI (`push_subscriptions`, `/v1/push|hooks|jobs`, `public/push-sw.js`, Settings → Notifications; the trigger + pg_cron SQL in `backend/supabase/push_hooks.sql` is applied at deploy time). New feature work is tracked as GitHub issues (label `feature`). REVEAL_AFTER_POSTING is true. Guide price tables are generated by `npm run catalog:sync`.
