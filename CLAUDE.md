# Pocket Home: notes for Claude Code

Private pixel room PWA for two people. Full spec: PROJECT_SPEC.md (follow its Section 0 working agreement).

**Active issue #6 (implementation and full delivery authorized):**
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

**Active issue #5 (Phase 5 handoff prepared / M5 review):** `feature/5-wardrobe-sprite-research`, created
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
