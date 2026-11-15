# PROJECT SPEC: A Shared Pixel Room for Two (PWA)

> **Issue #22 Phase 6 delivery preparation (2026-11-13):** Phase 5 is approved
> and pushed as `84a0c52`; main `c28a7f7` is already integrated. The
> [handoff](docs/ISSUE_22_PHASE_6_HANDOFF.md) records rollout/recovery, exact local
> gate evidence and remaining physical-device review. Gate preparation is
> committed before verification; the exact receipt/final handoff determines its
> result. No hosted rollout or PR publication has been requested.

> **Issue #22 Phase 5, local review checkpoint (2026-11-13):** Phase 4 is
> pushed as `f46ed4d`. [Interruption and cleanup work](docs/ISSUE_22_PHASE_5_LIFECYCLE.md)
> separates menu-feedback cancellation from room/account listening cancellation,
> fixes cold default-track preparation and stops uncertain listening. Targeted
> native checks cover saved media, legacy copies, races, all eight looks and
> resource bounds. New changes remain local for review; no new artwork, database
> migration or hosted change. Phase 6 remains separate.

> **Issue #22 Phase 4, local review checkpoint (2026-11-13):** Approved TV,
> record player and piano now enter the catalogue at 120/90/160 coins. Shared
> power/channel/track remains separate from explicit local listening; short piano
> notes are local, with no autoplay. [Implementation and review evidence](docs/ISSUE_22_PHASE_4_MEDIA.md)
> records native artwork, original sound provenance and device-test limits.
> Phase 3 is pushed as `a5993bb`; Phase 4 remains local for Review C. No hosted
> migration or Phase 5 implementation. Historical phase checkpoints follow.

> **Issue #22 Phase 3, local review checkpoint (2026-11-13):** Six lamps and
> the fireplace now support confirmed shared ON/OFF, accessible Interact controls,
> native touch use while seated, bounded glows/flames and saved read-only offline
> state. [Implementation/results](docs/ISSUE_22_PHASE_3_LIGHTS.md) include targeted
> Chromium/WebKit captures and explicit remaining device/lifecycle checks. Phase 2
> is pushed as `294f3bd`; Phase 3 awaits Review B. No hosted migration applied;
> TV/player/piano integration remains Phase 4. Earlier checkpoints below describe
> their phase at that time.

> **Issue #22 Phase 2 foundation (2026-11-13):** The approved object design now
> has additive migration 0027, independent placement/object state revisions,
> server-validated power/channel/track writes, atomic OFF on storage/area transfer,
> and confirmed-only v5 snapshots retaining older readers. No object UI/art/audio
> is enabled in gameplay by this phase and no hosted migration was applied.
> See [scope/phase tracker](docs/ISSUE_22_INTERACTIVE_OBJECTS_PLAN.md) and
> [targeted evidence/preview](docs/ISSUE_22_PHASE_2_FOUNDATION.md). Phase 3 and
> real JWT/API/renderer/browser/iPhone verification remain separate checkpoints.

> **Issue #21 production adoption (2026-11-12):** The user approved the Phase 2
> art and authorized Phases 3–7 together. This supersedes earlier pending gates.
> The eight existing looks now use the approved compact pose atlas; 26 explicit
> furniture entries cover 76 usable views and eight disabled sideways armchair
> views. Six large pieces have two independent spots. Local walking positions
> remain on exterior approach tiles while pose artwork anchors inside furniture.
> A cancellable controller and accessible Relax/Cancel/Stand up controls use
> scoped, temporary cooperative leases over the existing Realtime channel.
> Poses never enter the database, snapshots, wallet or normal movement packets.
> Membership handoff pauses grants and reconciles confirmed holds directly,
> because presence checkpoints can lag. Presence sends are coalesced to at most
> once per second; interaction broadcasts remain immediate. See
> [implementation and acceptance](docs/ISSUE_21_IMPLEMENTATION.md) for evidence,
> consistency limits and remaining physical-device review. One issue branch/PR;
> no unmerged #7 import, hosted data change, new workflow or paid service.

> **Issue #21 Phase 2 implementation (2026-11-12):** The user authorized closing
> the audit and completing the [two-style art proof](docs/ISSUE_21_PHASE_2_ART_PROOF.md).
> All eight looks now have native sit/sleep and entry/exit candidates, stage review,
> pair spacing and an isolated Phaser renderer. Art/choreography and approved
> temporary Chromium/WebKit checks pass; both browsers/server stopped. Visual
> review B remains pending.
> No production gameplay behavior or shipped asset changed.

> **Issue #21 Phase 1 update (2026-11-12):**
> [Sit/sleep architecture and review plan](docs/ISSUE_21_SIT_SLEEP_PLAN.md)
> proposes seven phases with art/animation approval gates, eight-character pose
> coverage, transformed furniture spots, cancellable local interactions and
> temporary shared occupancy. [Phase 1 audit](docs/ISSUE_21_PHASE_1_AUDIT.md)
> and [offline preview](docs/issue-21/phase-1/index.html) inventory eight looks,
> 26 furniture candidates and 84 views including flips. Existing sitting art is
> recoloured for inspection; a drawing kit supports new poses in current styles.
> Review A and capacity approval remain pending. No runtime behavior changes yet.
> The user-requested [rotation/paired pose review](docs/ISSUE_21_ROTATION_REVIEW.md)
> adds explicit logical-seat rules, 84 classified views (8 unavailable), independent
> pair layouts and source/new lying-body candidates for four LimeZu looks. Offline
> Chromium/WebKit gallery checks pass; both browsers stopped. Bumblebee, entry/exit,
> visual approval and production interactions remain unfinished.

> **Issue #7 current-main integration (2026-11-12):** PR #103 incorporates main
> `a5f7ba8`. Room styles use migration **0026**, after the shipped 0022–0025.
> [Integration checks and remaining issues](docs/ISSUE_7_MAIN_INTEGRATION.md)
> supersede the older prototype migration numbering and release order below.

> **Issue #7 Phase 4 complete (2026-11-06):**
> [Room navigation and individual styles](docs/ISSUE_7_AREA_SWITCHER_PLAN.md)
> builds on #1's existing switching, transfers, presence and offline foundation.
> It proposes saved walls/floors per area, legacy living-room compatibility,
> clearer thumb-accessible navigation/Shop targeting and versioned offline data.
> The requested design extension adds room preview cards, live partner-room
> badges/Go there, private Apply/Cancel previews, coordinated looks, Copy style
> and gentle room transitions. These reuse existing art/presence/audio, with no
> new coin costs. Only confirmed styles are shared or saved offline.
> Five phases and checks are recorded on `feature/7-area-switcher`, created from
> main `982f780` and synchronized with reviewed main `ccb9560`. The user authorized
> Phase 1; [foundation notes](docs/ISSUE_7_PHASE_1_FOUNDATION.md) describe additive
> migration 0022, the revisioned theme RPC, legacy living-room bridge and pure
> compatibility/private-draft contracts. M1 checks pass: 920 frontend tests,
> 29 tooling/safety checks, 176 fresh integration cases, one populated-upgrade
> rehearsal and all 17 SQL suites. The upgrade rehearsal caught and verified a
> deferred-trigger migration fix. The [read-only data preview](docs/issue-7/phase-1/preview.html)
> shows confirmed disposable results; all owned services and Docker Desktop
> stopped. Phase 1 checkpoint `d4f4bb1` is pushed. The user then authorized
> [Phase 2 styling](docs/ISSUE_7_PHASE_2_STYLING.md): selected-room Shop controls,
> private Try in room, four looks, Copy style and atomic Apply/Cancel now work.
> M2 checks pass: 946 frontend tests, static/build checks and 14 distinct browser
> checks per engine across sequential runs. The [screenshot gallery](docs/issue-7/phase-2/preview.html)
> uses Chromium for complete room art; the Windows WebKit display-buffer bug is
> independently reproduced and documented. Physical iPhone visual acceptance
> remains outstanding. Phase 2 checkpoint `7ed9187` is pushed. The user authorized
> [Phase 3 navigation](docs/ISSUE_7_PHASE_3_NAVIGATION.md): thumb-accessible Rooms,
> saved-style/furnishing cards, guarded partner badges/Go there, scoped dialogs
> and bounded fades. Edit now reserves a stable viewport so its controls cannot
> intercept floor taps or move the game under a drag. M3 checks pass: 977 frontend
> tests (31 new), 22 browser checks per engine, final keyboard-flow checks and
> lint/typecheck/format/catalogue/build. The [Phase 3 gallery](docs/issue-7/phase-3/preview.html)
> contains 24 actual screenshots, with the Windows WebKit limitation disclosed.
> All owned services and Docker Desktop stopped. No persistent preview or hosted
> data change. The user authorized Phase 3 push (`bc3590a`) and Phase 4.
> [Phase 4 evidence](docs/ISSUE_7_PHASE_4_OFFLINE_LIFECYCLE.md) tracks v4 saved
> styles, older/mixed-version copies, monotonic refresh and lifecycle checks.
> M4 passes: 1,005 frontend tests (28 new), 23 distinct browser journeys per
> engine across selected runs, three successful WebKit artwork repetitions,
> final static checks and production/PWA build. The final presence-ownership
> guard also clears its own sign-out/saved-copy state. Resource checks retain
> one canvas, 192 tiles, 25 textures and 201 objects across repeated navigation,
> previews and remounts. The [Phase 4 preview](docs/issue-7/phase-4/preview.html)
> contains 22 actual PNGs and raw measurements; local frame samples do not prove
> physical iPhone FPS. All owned temporary services/containers and Docker
> Desktop stopped. The user then authorized Phase 5/publication and approved
> full local temporary verification. Phase 4 `a585326` is pushed; reviewed main
> `6d53f97` is merged as `3d53924`, retaining characters, Settings connection and
> nudge fixes alongside room styles. The [final handoff](docs/ISSUE_7_PHASE_5_ACCEPTANCE.md)
> contains release/recovery and device limits. Full exact-commit gate results,
> cleanup and the single draft PR belong in its description and ignored receipt.
> Garden, roaming pets, additional properties and wardrobe remain separate issues.


> **Issue #6 implementation update (2026-11-06):** The
> [character options plan](docs/ISSUE_6_CHARACTER_OPTIONS_PLAN.md) adds Ari, Bea,
> Kai and Noor as four complete, free character presets. The eight-choice picker
> has two phone columns and four desktop columns, native radio keyboard controls
> and an explicit Save action. One layout description drives icons and room
> animation for both artwork families. Existing IDs, assets and profile/presence/
> offline keys remain; unknown keys are preserved during unrelated profile edits.
> Branch `feature/6-character-options` starts from main `982f780`. Selected CC0
> sheets are reused unchanged from #5 / merged PR #68, with pinned provenance;
> the research PR merged separately. #13 owns the creator/wardrobe editor and
> #63 extended sliders. No schema or economy change. Targeted browser acceptance
> passes in Chromium and WebKit; [screenshots and checks](docs/ISSUE_6_ACCEPTANCE.md)
> cover saving, partner/reconnect, native layout, mobile fit and offline reopening.
> The final clean-commit full gate is recorded in the PR; this is not a hosted release.
>
> **Issue #5 research update (2026-11-05):** The user selected Ordinary Bumblebee
> for the character creator/wardrobe research. Its
> [Phase 2 audit](docs/ISSUE_5_PHASE_2_BUMBLEBEE.md) verifies embedded CC0,
> separate appearance layers and four-direction core animations. The 32x32,
> four-frame layout is demonstrated in the isolated
> [Phase 3 proofs](docs/ISSUE_5_PHASE_3_PROOFS.md). Eight sample looks and targeted
> Chromium/WebKit checks are complete; user visual acceptance of size, timing
> and label spacing remains pending before a production renderer change.
> The user authorized Phase 4; its
> [regression/resource checkpoint](docs/ISSUE_5_PHASE_4_VERIFICATION.md) is complete:
> 26 new art regressions, 178 combinations / 5,696 frames and seven checks per
> browser engine pass. Approved temporary services stopped. The user authorized
> [Phase 5's final recommendation/handoff](docs/ISSUE_5_PHASE_5_RECOMMENDATION.md),
> now prepared: recommend native Bumblebee layers and a basic Person/Clothes
> editor sharing #13's save/sync foundation. Final visual settings, production
> scope and M5 acceptance remain for review; no production creator is shipped.
> Creator work is research only: existing characters and profile data remain
> unchanged. Pre-PR verification also exposed a moving pet's pat reaction being
> cancelled immediately; the user approved the minimal pause-and-resume fix and
> deterministic regression. The same fix landed through merged PR #62 and is
> retained from main, as recorded in the [handoff](docs/ISSUE_5_PR_HANDOFF.md).
> The [tracker](docs/ISSUE_5_WARDROBE_SPRITE_PLAN.md) retains the phase
> checkpoints; detailed Sims/Skyrim-style sliders are deferred to
> [#63](https://github.com/suryaansh2002/pocket-home/issues/63).
>
> **Issue #60 bugfix update (2026-11-05):** Pet Play/throw input now belongs to
> the scene view that opened it. Changing rooms, entering Edit, opening Details
> or removing the pet cancels pending local interaction state. A stale throw
> cannot consume the next room's movement tap. Valid living-room simulation and
> partner events continue while hidden. The ball uses an original pixel drawing
> with a short flight and static reduced-motion alternative; hearts and ball
> drawings have explicit bounded cleanup. Findings, regression results and the
> outstanding physical iPhone freeze investigation are tracked in
> [issue #60 notes](docs/ISSUE_60_PET_PLAY_MOVEMENT.md). No SQL migration or new
> economy behaviour is involved; local implementation is not a hosted release.
>
> The approved small-animation follow-up adds local ready feedback, one landing
> bounce, catch sparkle, facing/nodding on pats, confirmed feeding feedback and
> control transitions. All have reduced-motion alternatives and bounded cleanup.
> [Polish tracker](docs/ISSUE_60_ANIMATION_POLISH.md) records verification.
> Returning/carrying the ball and dedicated species/character art are deferred
> to separate issue #61.

> **Issue #3 development update (2026-11-04):** Furniture rotation and interaction
> audio share one branch/PR. Local checkpoints M1?M5 are complete; Phase 5 implementation and
> verification are recorded in [Phase 5 evidence](docs/ISSUE_3_PHASE_5_CONTROLS.md).
> The [seven-phase tracker](docs/ISSUE_3_FURNITURE_ROTATION_PLAN.md) remains the
> active issue plan, separate from the original product phases below.
>
> Two approved sofas have genuine native views and shared drawing/geometry.
> Rotate keeps the top-left tile; drafts retain changes until Place; versioned
> full-pose writes, monotonic sync and reconciliation protect partner edits.
> New offline snapshots use v3; v1/v2 copies still open read only. Modern invalid
> data never silently becomes a zero-angle legacy pose. Paused contract-2 houses
> can preserve existing directions but cannot make new turns.
>
> Typed local sound owners cover furniture, navigation, pets, purchases, social
> actions and the three registered games. Wallet refreshes and remote events are
> silent; reward cues require actual award results. Shared lifecycle/resource
> bounds, 35 original WAVs, 30% initial volume and optional footsteps remain.
>
> Migration 0021 and generated catalogue capabilities retain off-by-default house
> activation. No hosted SQL/enablement, economy change or new asset selection
> occurs in Phase 5. The oldest recorded direct-PATCH client is intentionally
> write-blocked after 0021 and must upgrade; the seven-argument RPC is a separate
> compatibility path. [Phase 3 evidence](docs/ISSUE_3_PHASE_3_AUDIO.md) retains
> native PCM results and the Windows WebKit API gap. Actual physical listening
> remains Phase 6. Ask before services; interactive preview remains off.
>
> **Issue #2 development update (2026-11-03):** All 113 room-art additions were
> selected in Phase 1 (`8b91e68`). Phase 2 (`1195e49`, pushed) prepares a reproducible
> atlas and shared image lookup. Phase 3 adds 113 paid entries to the 50 existing
> catalogue entries and generates matching SQL/guide tables. No schema migration
> is needed. Starter grants, existing prices and house rules are unchanged.
> Hosted catalogue application is a separate release action. Progress:
> [art plan](docs/ISSUE_2_ROOM_ART_PLAN.md),
> [Phase 2 evidence](docs/ISSUE_2_PHASE_2_PREPARATION.md),
> [Phase 3 evidence](docs/ISSUE_2_PHASE_3_CATALOGUE.md).
> Saved per-room wall/floor choices remain issue #7.
> Phase 4 automated/visual acceptance and remaining manual phone checks are in
> [docs/ISSUE_2_PHASE_4_ACCEPTANCE.md](docs/ISSUE_2_PHASE_4_ACCEPTANCE.md).
> Local tests pass; physical-device results and hosted release actions are
> recorded separately when performed.

> **Issue #1 update (2026-11-01):** The approved house design and phase tracker are
> in [docs/ISSUE_1_HOUSE_AREAS_PLAN.md](docs/ISSUE_1_HOUSE_AREAS_PLAN.md).
> Migration 0011 adds the database foundation: four free starter rooms, six total
> spaces with per-template caps, custom names and 200-base Fibonacci purchases.
> Phase 3 adds room switching/naming, quoted purchases, area-aware placement and
> presence, living-room pet continuity and version 2 offline snapshots. Expansion
> still defaults off pending Phase 4 compatibility/release acceptance. Client notes:
> [docs/ISSUE_1_PHASE_3_CLIENT.md](docs/ISSUE_1_PHASE_3_CLIENT.md). The original product
> phases below are separate from this issue's phases. Database/API details are in
> [docs/ISSUE_1_PHASE_2_DATABASE.md](docs/ISSUE_1_PHASE_2_DATABASE.md).
> Phase 4's controlled rollout and recovery steps are in
> [docs/ISSUE_1_RELEASE_CHECKLIST.md](docs/ISSUE_1_RELEASE_CHECKLIST.md).

> **For Claude Code:** Read this whole document before writing any code. Then follow Section 0 ("Working agreement") exactly. Build phase by phase (Section 15). Stop at the end of each phase for the human to test.

---

## 0. Working agreement (how you, Claude Code, should work)

1. **Build in the phases in Section 15, in order.** Do not jump ahead. After each phase: summarise what you built, list how to test it, commit, and **stop and wait for the human** to confirm before starting the next phase.
2. **Ask before deviating.** If something in this spec is wrong, impossible, or you see a clearly better option, say so and propose the change. Do not silently swap technologies.
3. **Never invent or guess secrets.** Never ask the human to paste keys, passwords, or tokens into chat or into any committed file. Secrets and keys go only in `.env.local` / `server/.env` (git-ignored) or in the Vercel, Render, and GitHub Actions secret settings. See Section 3.
4. **Use current documentation, not memory,** for fast-moving libraries (Phaser, Supabase JS, vite-plugin-pwa, Tailwind, Vite). Install the latest stable versions and check their docs for the current API before using it.
5. **Keep the code approachable.** One of the two builders is not a daily coder. Prefer clear names, small files, short comments explaining the *why*, and a `README.md` that explains setup and how to add furniture/pets/quests.
6. **Create a `CLAUDE.md`** in the repo root during Phase 0 summarising: stack, folder layout, commands, conventions, and the current phase. Keep it updated.
7. **Commit often** with clear messages. One commit per logical step, at least one tag per finished phase (`phase-0-done`, etc.).
8. **Original art only from licensed sources.** Do not copy art, text, code, or branding from the app "Peeps" or any other app. We use free asset packs (Section 18) and our own code. The Peeps App Store screenshots may be used purely as a **mood/layout reference**.

---

## 1. Project overview

A private, cozy, pixel-art "online home" for **exactly two people** (a couple). It is inspired by the idea of the app *Peeps - Live with Friends*, but it is a personal project, not a commercial product. No public users, no payments, no moderation, no ads.

**Core idea:** both people open the app and appear together in a shared pixel room. They can walk around, decorate it, send each other daily photo "quests", look after shared pets, and earn coins.

**Platforms:** a **responsive web app installed as a PWA**. Both people use iPhones (iOS Safari, Add to Home Screen). One uses a Mac, the other a Windows PC for development. It must also work well in a laptop/desktop browser.

**Non-goals (v1):** App Store release, native widgets, mini-games, text chat, more than 2 users per room, monetization, multiple languages.

---

## 2. Decisions already made

| Topic | Decision |
|---|---|
| App type | PWA (installable website), responsive phone + laptop |
| Frontend | React + TypeScript + Vite |
| Room engine | Phaser 3 (canvas), embedded inside the React app |
| Backend (data) | Supabase (Auth, Postgres, Realtime, Storage), free tier |
| Backend (server) | **FastAPI (Python) on Render free tier**, kept awake by UptimeRobot. Used for server-side extras (push notifications, scheduled jobs, webhooks), **not** for core gameplay. See Section 9b |
| Frontend hosting | **Vercel** (Hobby, free). Repo stays **private** |
| Frontend framework | Vite + React (deliberately not Next.js: the app is 100% client-side, so Next adds complexity without benefit) |
| Camera view | 3/4 top-down (RPG style: wall along the top, floor viewed from above) |
| Art | LimeZu Modern Interiors (16x16) for rooms/furniture/characters, inkBubi's CC0 animal sample for pets, Kenney CC0 as fallback. Already researched, see Section 18 |
| Users | Exactly 2, one shared room, one shared coin wallet |
| v1 features | Shared live room with both avatars, furniture + wall decorating, daily photo quests + shared feed, pets + coins |
| Not in v1 | Mini-games, push notifications, widgets, layered avatar customization, whiteboard (all in Backlog, Section 17) |
| Budget | **Zero for hosting and services.** No paid Apple developer account. The only optional spend is a few dollars for the full LimeZu art pack (Section 18) |

---

## 3. What the human must provide

Claude Code: **ask the human for these at the start of Phase 0 if the blanks below are not filled in.** Do not proceed with placeholders silently where a real value is needed.

### 3.1 Fill-in values

Values marked **(suggested)** are defaults proposed for the human. Claude Code: confirm them with the human before using them, and ask for anything still blank.

```
APP_NAME:            Pocket Home                     (chosen; 11 characters, check it isn't cut off under the iPhone icon, else use short_name "PocketHome")
APP_TAGLINE:         A tiny home for two, in your pocket.  (suggested)
PERSON_A_DISPLAY:    Suryaansh                       (the human; can be changed later in Settings)
PERSON_B_DISPLAY:    Aishwarya                       (her; can be changed later in Settings)
ROOM_NAME_DEFAULT:   Our Nook                        (suggested; she can rename it in the app)
TIMEZONE (IANA):     Asia/Singapore                  (suggested; change if either of you lives in a different timezone. This decides when the daily quest rolls over)
GITHUB_REPO_NAME:    pocket-home                     (suggested; lowercase, no spaces; keep the repo private)
GITHUB_USERNAME:     suryaansh2002
```

For the Supabase project, pick the region closest to both of you (for Singapore, the Southeast Asia / Singapore region).

### 3.2 Accounts and setup the human does themselves

- A **GitHub** account and an empty **private** repo (private because of asset licences; Vercel supports this on its free plan, check current terms).
- A **Vercel** account connected to GitHub (frontend hosting).
- A **Render** account (FastAPI hosting) and an **UptimeRobot** account (keep-alive pings). **Tell Claude Code what else already runs in your Render workspace**, because of the free-hours limit explained in Section 9b.
- A **Supabase** account with one new project (free tier). Region: the closest to the two users.
- In the Supabase dashboard, the human will copy two values into `.env.local`:
  - `VITE_SUPABASE_URL` (Project URL)
  - `VITE_SUPABASE_ANON_KEY` (the "anon" key, which newer dashboards may label "publishable")
- **Never** use or request the `service_role` / "secret" key anywhere in the client or repo. It may exist only as an environment variable on the Render server, and only if a server endpoint genuinely needs it.

### 3.3 Environment files

Create `.env.example` (committed) and tell the human to copy it to `.env.local` (git-ignored):

```
VITE_SUPABASE_URL=
VITE_SUPABASE_ANON_KEY=
VITE_ROOM_TIMEZONE=
VITE_API_BASE_URL=            (the Render URL; http://localhost:8000 in dev)
```

The server has its own `server/.env.example` (see Section 9b). Real values go in the Render dashboard, and in `server/.env` (git-ignored) for local development.

Make sure `.gitignore` excludes `.env.local`, `.env*.local`, `node_modules`, `dist`, `server/.env`, `server/.venv`, `__pycache__`, and `art/raw/` (raw downloaded asset packs may have licenses forbidding redistribution; see Section 18).

---

## 4. Tech stack

Use the **latest stable** of each. Verify current docs.

- **Vite + React + TypeScript** (strict mode on)
- **Phaser 3** for the room scene
- **Zustand** for app state
- **@supabase/supabase-js** v2
- **vite-plugin-pwa** (Workbox) for manifest + service worker
- **Tailwind CSS** for UI styling, with a small set of custom pixel-style components
- **EasyStar.js** (or similar small A* library) for tap-to-walk pathfinding
- **idb-keyval** for tiny offline caches
- **Vitest** for unit tests of pure logic
- **ESLint + Prettier**
- Self-hosted fonts via `@fontsource/*` (no Google Fonts CDN, so the app works offline)
- **Server (in `server/`):** Python (latest stable that Render supports), FastAPI, Uvicorn, Pydantic v2, httpx, PyJWT (or the verification method Supabase currently recommends), pytest, ruff; `pywebpush` arrives in Phase 7. See Section 9b.

### Architecture principle
**React owns all UI** (menus, feed, shop, bottom sheets, forms). **Phaser owns only the room canvas.** They communicate through a small, typed event bus + Zustand store. Phaser never fetches from Supabase directly; a data layer (`src/data/`) does, and pushes state in.

**The client talks to two backends:** Supabase (everything core) and FastAPI (server-side extras only). The split is defined in Section 9b. Core gameplay must keep working even if the FastAPI service is asleep or down.

---

## 5. Repository structure

```
/
├─ CLAUDE.md
├─ README.md
├─ PROJECT_SPEC.md              (this file)
├─ .env.example
├─ vercel.json                  (SPA rewrite + no-cache header for sw.js)
├─ .github/workflows/ci.yml     (lint, tests, build for web and server; later the scheduled job calls)
├─ docs/
│  ├─ reference/                (human drops Peeps screenshots here; mood reference only)
│  └─ ASSETS.md                 (every asset pack used: name, author, URL, license)
├─ art/
│  └─ raw/                      (git-ignored: original downloaded packs)
├─ public/
│  ├─ icons/                    (192, 512, maskable-512, apple-touch-180)
│  └─ assets/                   (processed sprites/atlases actually used by the game)
├─ supabase/
│  ├─ migrations/0001_init.sql
│  └─ seed_catalog.sql          (generated, see 8.5)
├─ scripts/
│  └─ generate-catalog-sql.ts
├─ server/                      (FastAPI service, deployed to Render; see Section 9b)
├─ src/
│  ├─ main.tsx
│  ├─ app/                      (shell, routing/tabs, layout, providers)
│  ├─ ui/                       (reusable pixel-style components)
│  ├─ features/
│  │  ├─ auth/
│  │  ├─ pairing/
│  │  ├─ room/                  (React wrapper around Phaser + HUD)
│  │  ├─ decorate/              (edit mode UI, inventory, shop)
│  │  ├─ quests/                (today's quest, camera/upload, feed, reactions)
│  │  ├─ pets/
│  │  └─ settings/
│  ├─ game/                     (Phaser: scenes, entities, grid, pathfinding, input)
│  │  ├─ config.ts              (TILE_SIZE, ROOM_COLS, ROOM_ROWS, etc.)
│  │  ├─ catalog.ts             (SOURCE OF TRUTH for items; see 8.5)
│  │  ├─ scenes/
│  │  └─ entities/
│  ├─ data/                     (Supabase client, queries, RPC wrappers, realtime)
│  ├─ lib/                      (date/timezone helpers, image compress, streak logic)
│  └─ styles/
└─ tests/
```

---

## 6. Visual design and responsive layout

### 6.1 Mood
Cozy, warm, soft, chunky pixel UI. Calm, not busy. Think "a tiny apartment at dusk". The human will save Peeps screenshots in `docs/reference/`; **look at them** for layout and mood and tell the human how you interpreted them before styling in earnest. These tokens are the defaults until told otherwise:

| Token | Hex | Use |
|---|---|---|
| `dusk` | `#2A2145` | App background / chrome |
| `ink` | `#3A2E4F` | Text on light panels, borders |
| `mist` | `#F3EEFF` | Panel surfaces |
| `berry` | `#E8527A` | Primary accent, important buttons |
| `mint` | `#7FD6B2` | Success, "online", valid placement |
| `sky` | `#8CC8FF` | Secondary accent, info |
| `butter` | `#FFD86B` | Coins, streak flame |
| `blush` | `#FF8FA3` | Reactions, hearts, invalid placement |

Define them as CSS variables and Tailwind theme tokens. Do not scatter raw hex values in components.

### 6.2 Type
- A pixel display font (e.g. `Pixelify Sans`, via `@fontsource`) for headings, labels, and numbers in the HUD.
- A clean, readable sans for body text, captions, and inputs (not pixel; readability matters).
- All text inputs: **font-size at least 16px** (prevents iOS Safari auto-zoom on focus).

### 6.3 Pixel-crisp rendering
- Canvas and any sprite images: `image-rendering: pixelated`.
- Phaser config: `pixelArt: true`, `roundPixels: true`, no antialiasing.
- UI borders: chunky 2px dark borders with a 2px inner highlight; slightly stepped corners. Keep it simple and consistent.

### 6.4 Breakpoints and layouts

**Phone portrait (< 640px), the primary target**
```
┌──────────────────────┐
│ HUD: coins · streak ·│  (safe-area top padding)
│ partner online dot   │
├──────────────────────┤
│                      │
│   ROOM CANVAS        │  (fit to width, keep aspect)
│                      │
├──────────────────────┤
│  (context area /     │
│   bottom sheet)      │
├──────────────────────┤
│ Room Quests Feed Pets│  bottom tab bar (safe-area bottom padding)
│        Shop          │
└──────────────────────┘
```
Panels (shop, inventory, quest camera, pet details) open as **bottom sheets** that slide up and can be dragged/tapped down.

**Tablet / phone landscape (640 to 1023px):** room canvas on the left, a collapsible side panel on the right, tab bar becomes a slim vertical rail.

**Desktop (>= 1024px)**
```
┌────┬───────────────────────┬──────────────┐
│Nav │   ROOM CANVAS         │ Context panel│
│rail│   (centered, scaled   │ (feed /      │
│    │    to fit, max width) │  quests /    │
│    │                       │  shop)       │
└────┴───────────────────────┴──────────────┘
```

### 6.5 Responsive and touch rules (important)
- Use `100dvh` (not `100vh`). The layout must never scroll the page body; only inner panels scroll.
- Honour safe areas: `padding: env(safe-area-inset-*)`. Set `viewport-fit=cover`.
- `overscroll-behavior: none` on the app root to stop pull-to-refresh and rubber-banding.
- Canvas: `touch-action: none`. UI elsewhere: `touch-action: manipulation` (kills double-tap zoom). Do **not** disable pinch zoom globally in the viewport meta (accessibility).
- All tap targets at least 44x44 CSS px.
- `user-select: none` on game UI; allow selection in text inputs and captions.
- Phaser scale: scale the canvas to fit its container with preserved aspect ratio; re-fit on resize/orientation change; the camera zoom is derived from container width / room pixel width. Non-integer zoom is acceptable with nearest-neighbour filtering.
- Respect `prefers-reduced-motion` (disable non-essential animation, e.g. screen shake, bouncing UI).
- Keyboard: all main actions reachable; visible focus rings on every interactive element.

### 6.6 Copy and tone
Plain, friendly, short. Sentence case. Buttons say exactly what they do ("Take photo", "Place item", "Save layout"). Errors say what went wrong and what to do. Empty states invite an action ("No photos yet. Today's quest is waiting.").

---

## 7. Room and game specification

### 7.1 Grid and constants (`src/game/config.ts`)
- `TILE_SIZE`: match the chosen asset pack (16 or 32). Single constant; never hard-code.
- `ROOM_COLS = 16`, `ROOM_ROWS = 12` (tweak after seeing the art).
- The top `WALL_ROWS = 3` rows are the **wall band** (wall art, windows, posters). The rest is **floor** (walkable, furniture goes here).
- Anything placeable has: `placement: 'floor' | 'wall' | 'rug'`, `footprint: {w, h}` in tiles, `blocksWalking: boolean`.
  - `floor` items occupy tiles and usually block walking.
  - `rug` items sit on the floor but do **not** block walking and render under everything.
  - `wall` items snap only to the wall band.

### 7.2 Rendering and depth
- Entities (avatars, pets, furniture) are depth-sorted by the **bottom edge y** of their sprite so walking behind a sofa looks right.
- Wall and floor are drawn as tiled layers chosen by `rooms.wall_key` and `rooms.floor_key`.

### 7.3 Avatars and movement
- Each player has a character sprite (from `profiles.character_key`), 4-direction walk animation + idle.
- **Controls**
  - Touch / mouse: **tap or click a floor tile to walk there** (A* over the walkable grid; recompute when furniture changes).
  - Keyboard (desktop): **WASD / arrow keys** for free movement with collision against blocking tiles.
- Own avatar moves locally immediately (no waiting on the network). Remote avatar is **interpolated** toward received positions.
- Show a small name label above each avatar and a coloured ring using `profiles.accent_color`.
- Remote avatar disappears (or greys out) when the partner is offline; show an "online" dot in the HUD from Presence.

### 7.4 Edit (decorate) mode
- Toggle with an "Edit room" button. In edit mode, normal walking is disabled.
- Tap/click a placed item to select it. Selected item shows: **Move** (drag), **Flip**, **Store** (return to inventory).
- Dragging snaps to the grid. Show a ghost preview: **mint** tint if the position is valid, **blush** tint if invalid (overlap, outside bounds, wrong placement type, or would trap an avatar / block all paths to the door area).
- "Inventory" sheet lists unplaced items; tap one to enter placing mode.
- Changes are saved on "Done" (single batched write) **or** per drop; choose per drop with optimistic update + rollback on error. The partner sees changes live.
- **Conflict rule:** last write wins. If the partner moves an item you're dragging, cancel your drag gracefully.

### 7.5 Pets in the room
- Pets wander randomly on walkable tiles, pause, idle-animate, and occasionally "sleep" in a spot. Sleeping is a curled-up side pose (sheet row 8, drawn facing left and flipped for right); playing (row 9) happens after a pat or a caught ball and, for a loved pet, spontaneously. `PetSim.play` and `playful` drive it, the host broadcasts an optional `playing` flag, and reduced motion holds the first frame. Rows 8 and 9 are derived from the idle art by `scripts/process_pets.py` for every species (issue #16, see ASSETS.md).
- **Sync approach:** to avoid both clients simulating different paths, the **pet host** is the online user with the lexicographically smaller `user_id`. The host simulates and broadcasts pet positions at ~2 Hz; the other client interpolates. If a user is alone, they simulate locally. Persisting pet positions to the DB is **not** required; pets can start at a default tile on load.
- Tapping a pet in the room pats it (issue #11): `PetsLayer.react` hops it and floats a heart (reduced motion: no movement, the heart just shows), `playSound('purr')`, and the pet action bar (`features/pets/PetActions.tsx`) appears with **Play** and **Details** and hides itself after 8 s or when the floor is tapped. Details opens the pet sheet (name, species, rarity, fullness, feed button, "Feeling loved"), which is also reachable from the Pets tab.
- **Play:** Play arms `usePetUi.throwFor`; the next floor tap on a walkable tile drops a 🎾 there. Whichever phone is simulating the pets (`isPetHost`, or the one running them because the host went quiet) sends the pet along `startChase` (`game/pets.ts`); both phones remove the ball and react when the pet is within 9 px of it, or after 12 s.
- **Sync:** pats and throws go over a `pet-fx` realtime broadcast (`PetFx` in `game/petsNet.ts`), validated by `acceptPetFx` (from the partner, about the living area, whole-number tile). The state that outlasts the moment is `pets.last_petted_at`, written by `pet_interact(p_pet)` (migration 0020: members only, at most one write per pet per 10 s, never changes fullness or coins; clients cannot write the column). `isLoved` (two hours) drives the 💗 emote and the sheet line. There is deliberately no coin reward and no decay: attention is a nicety, never a chore.
- **Welcome and wave (#112):** `PetFx` also carries `greet` (an arriver says where they stand; the host's nearest free pet walks to them, then does the pat reaction, which the host also sends as a `pet` effect so the other phone shows it) and `wave` (a 👋 over the sender for two seconds). `scheduleArrival` emits `welcome` when a real arrival finds the partner already home (the same 10 minute tab gap as #98, no notification); a per-arriver one minute dedupe and an eight second bound live in `PetsLayer`. Tapping the partner opens `PartnerActions` (Wave, one per three seconds). Older apps ignore both kinds. No database or server change.
- **Together moments (#23):** `game/together.ts` derives, from the furniture session's settled claims, what I am doing (`restingNow`: sit or sleep, only once settled) and whether another person is settled on the very same item, placement and area (`togetherNow`). `data/together.ts` (`startTogether`, started per realtime connection beside the furniture session) publishes that in `useTogether`, claims the cosy-time reward 30 seconds after togetherness starts (every 30 more while it lasts, 5 seconds on `too_soon`, never again for the day on `daily_cap`/`no_partner`; the server decides everything and a bad reply never touches the wallet), and asks the server for the goodnight push when I settle into a bed (if `tellPartnerWhenSleeping`, online, partner present). `TogetherFx` floats at most four hearts (one still heart with reduced motion); `SleepScreen` dims the room while I sleep and wakes me with one tap. `POST /v1/presence/asleep` (`services/goodnight.py`) resolves the partner from the caller's house, claims `room_members.last_goodnight_notified_at` atomically (cooldown `POCKET_GOODNIGHT_COOLDOWN_MINUTES`, default 360) and sends "<name> went to bed." with kind `goodnight`; it takes no body. Development builds only: `window.__POCKET_COSY_MS__` shortens the 30 seconds for browser tests.
- **Finding furniture (#116):** the Shop (Furniture and Decor tabs) and the Edit Inventory have a name search, room chips and personal favourites. `game/collections.ts` gives every purchasable piece exactly one room (Bedroom, Kitchen, Living room, Bathroom, Study) by ordered prefix rules, and a test fails for a piece no rule covers. `game/catalogFilter.ts` combines room, search and favourites. Favourites live in `data/favourites.ts` in `localStorage` under `pocket.favourites.v1:<user>:<house>`, bounded to 200, pruned of unknown pieces, safe if storage is blocked; they are personal to the account on this device and never shared or synced. No database, server or catalogue-seed change. Saved arrangements are a later phase (see `docs/ISSUE_116_FAVOURITES_PLAN.md`).

---

## 8. Data model (Supabase / Postgres)

Put everything below in `supabase/migrations/0001_init.sql` (split into sensible migrations if preferred). The human runs it in the Supabase SQL editor (or via the Supabase CLI if you set that up). **Review and fix any syntax issues when you test it; the SQL below is the intended design.**

### 8.1 Tables

```sql
-- ============ PROFILES ============
create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null default 'Me',
  character_key text not null default 'char_01',
  accent_color text not null default '#E8527A',
  created_at timestamptz not null default now()
);

create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, display_name)
  values (new.id, coalesce(new.raw_user_meta_data->>'display_name', 'Me'));
  return new;
end $$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- ============ ROOMS ============
create table public.rooms (
  id uuid primary key default gen_random_uuid(),
  name text not null default 'Our room',
  invite_code text not null unique,
  timezone text not null default 'UTC',
  wall_key text not null default 'wall_default',
  floor_key text not null default 'floor_default',
  coins integer not null default 100 check (coins >= 0),
  streak_count integer not null default 0,
  best_streak integer not null default 0,
  last_streak_date date,
  created_by uuid not null references auth.users(id),
  created_at timestamptz not null default now()
);

create table public.room_members (
  room_id uuid not null references public.rooms(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  joined_at timestamptz not null default now(),
  primary key (room_id, user_id)
);
create unique index room_members_one_room_per_user on public.room_members(user_id);

-- ============ CATALOG (what can be bought/placed) ============
create table public.catalog (
  key text primary key,
  kind text not null check (kind in ('furniture','decor','wall','floor','food','egg')),
  name text not null,
  price integer not null default 0 check (price >= 0),
  purchasable boolean not null default true
);

-- ============ OWNED ITEMS (one row per owned instance) ============
create table public.items (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms(id) on delete cascade,
  item_key text not null references public.catalog(key),
  is_placed boolean not null default false,
  tile_x smallint,
  tile_y smallint,
  flipped boolean not null default false,
  created_at timestamptz not null default now()
);
create index items_room_idx on public.items(room_id);

-- ============ PETS ============
create table public.pet_species (
  key text primary key,
  display_name text not null,
  rarity text not null check (rarity in ('common','uncommon','rare')),
  weight integer not null check (weight > 0)
);

create table public.pets (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms(id) on delete cascade,
  species_key text not null references public.pet_species(key),
  name text not null,
  fullness smallint not null default 100 check (fullness between 0 and 100),
  last_fed_at timestamptz not null default now(),
  created_at timestamptz not null default now()
);

create table public.eggs (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms(id) on delete cascade,
  egg_key text not null default 'egg_basic',
  hatches_at timestamptz not null,
  hatched boolean not null default false,
  created_at timestamptz not null default now()
);

-- ============ QUESTS ============
create table public.quest_posts (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms(id) on delete cascade,
  user_id uuid not null references auth.users(id),
  quest_date date not null,
  prompt_key text not null,
  photo_path text not null,
  thumb_path text,
  caption text check (char_length(caption) <= 200),
  created_at timestamptz not null default now(),
  unique (room_id, user_id, quest_date)
);

create table public.reactions (
  post_id uuid not null references public.quest_posts(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  emoji text not null check (emoji in ('❤️','😂','😮','🥹','🔥')),
  primary key (post_id, user_id)
);
```

### 8.2 Helper functions and RLS

```sql
create or replace function public.is_room_member(rid uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from room_members where room_id = rid and user_id = auth.uid());
$$;

create or replace function public.shares_room_with(uid uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (
    select 1 from room_members a join room_members b on a.room_id = b.room_id
    where a.user_id = auth.uid() and b.user_id = uid
  );
$$;

alter table public.profiles     enable row level security;
alter table public.rooms        enable row level security;
alter table public.room_members enable row level security;
alter table public.catalog      enable row level security;
alter table public.items        enable row level security;
alter table public.pet_species  enable row level security;
alter table public.pets         enable row level security;
alter table public.eggs         enable row level security;
alter table public.quest_posts  enable row level security;
alter table public.reactions    enable row level security;

-- profiles
create policy "read self or roommate" on public.profiles for select to authenticated
  using (id = auth.uid() or public.shares_room_with(id));
create policy "update own profile" on public.profiles for update to authenticated
  using (id = auth.uid()) with check (id = auth.uid());

-- rooms (clients may only edit name/wall/floor; coins & streaks only change via server functions)
create policy "members read room" on public.rooms for select to authenticated
  using (public.is_room_member(id));
create policy "members update room" on public.rooms for update to authenticated
  using (public.is_room_member(id)) with check (public.is_room_member(id));
revoke update on public.rooms from authenticated;
grant update (name, wall_key, floor_key) on public.rooms to authenticated;

-- room_members (read only; writes via RPC)
create policy "members read members" on public.room_members for select to authenticated
  using (public.is_room_member(room_id));

-- catalog / species (read only)
create policy "read catalog" on public.catalog for select to authenticated using (true);
create policy "read species" on public.pet_species for select to authenticated using (true);

-- items (client may only move/flip/store; buying is via RPC)
create policy "members read items" on public.items for select to authenticated
  using (public.is_room_member(room_id));
create policy "members update items" on public.items for update to authenticated
  using (public.is_room_member(room_id)) with check (public.is_room_member(room_id));
revoke update on public.items from authenticated;
grant update (is_placed, tile_x, tile_y, flipped) on public.items to authenticated;

-- pets / eggs (read; rename pets only)
create policy "members read pets" on public.pets for select to authenticated
  using (public.is_room_member(room_id));
create policy "members update pets" on public.pets for update to authenticated
  using (public.is_room_member(room_id)) with check (public.is_room_member(room_id));
revoke update on public.pets from authenticated;
grant update (name) on public.pets to authenticated;
create policy "members read eggs" on public.eggs for select to authenticated
  using (public.is_room_member(room_id));

-- quest posts
create policy "members read posts" on public.quest_posts for select to authenticated
  using (public.is_room_member(room_id));
create policy "post as self" on public.quest_posts for insert to authenticated
  with check (user_id = auth.uid() and public.is_room_member(room_id));

-- reactions
create policy "members read reactions" on public.reactions for select to authenticated
  using (exists (select 1 from public.quest_posts p
                 where p.id = post_id and public.is_room_member(p.room_id)));
create policy "react as self" on public.reactions for insert to authenticated
  with check (user_id = auth.uid() and exists (select 1 from public.quest_posts p
                 where p.id = post_id and public.is_room_member(p.room_id)));
create policy "change own reaction" on public.reactions for update to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "remove own reaction" on public.reactions for delete to authenticated
  using (user_id = auth.uid());
```

### 8.3 Server functions (RPC)

All are `security definer`, `set search_path = public`, and must check `auth.uid()`.

```sql
-- Create a room and become its first member. Returns the room (incl. invite_code).
create or replace function public.create_room(p_name text, p_timezone text)
returns public.rooms language plpgsql security definer set search_path = public as $$
declare r public.rooms; code text;
begin
  if auth.uid() is null then raise exception 'not authenticated'; end if;
  if exists (select 1 from room_members where user_id = auth.uid()) then
    raise exception 'already in a room';
  end if;
  loop
    code := upper(substr(md5(random()::text || clock_timestamp()::text), 1, 6));
    exit when not exists (select 1 from rooms where invite_code = code);
  end loop;
  insert into rooms (name, timezone, invite_code, created_by)
    values (coalesce(nullif(trim(p_name), ''), 'Our room'), p_timezone, code, auth.uid())
    returning * into r;
  insert into room_members (room_id, user_id) values (r.id, auth.uid());
  -- TODO (Claude Code): insert starter items for this room (a few free pieces of
  -- furniture, already placed at sensible tiles) using catalog keys marked as starter.
  return r;
end $$;

-- Join with an invite code. Max 2 members per room.
create or replace function public.join_room(p_code text)
returns public.rooms language plpgsql security definer set search_path = public as $$
declare r public.rooms;
begin
  if auth.uid() is null then raise exception 'not authenticated'; end if;
  select * into r from rooms where invite_code = upper(trim(p_code));
  if not found then raise exception 'invalid invite code'; end if;
  if exists (select 1 from room_members where user_id = auth.uid()) then
    raise exception 'already in a room';
  end if;
  if (select count(*) from room_members where room_id = r.id) >= 2 then
    raise exception 'room is full';
  end if;
  insert into room_members (room_id, user_id) values (r.id, auth.uid());
  return r;
end $$;

-- Buy an item with room coins.
create or replace function public.buy_item(p_room uuid, p_item_key text)
returns public.items language plpgsql security definer set search_path = public as $$
declare v_price int; it public.items;
begin
  if not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  select c.price into v_price from catalog c where c.key = p_item_key and c.purchasable;
  if v_price is null then raise exception 'item not available'; end if;
  update rooms set coins = coins - v_price where id = p_room and coins >= v_price;
  if not found then raise exception 'not enough coins'; end if;
  insert into items (room_id, item_key) values (p_room, p_item_key) returning * into it;
  return it;
end $$;
```

**Claude Code must also write these RPCs, following the same pattern** (membership check, atomic coin spend, clear error messages):

- `buy_egg(p_room uuid)`: spends coins (price from `catalog` where `kind='egg'`), inserts an `eggs` row with `hatches_at = now() + interval '30 minutes'`.
- `hatch_egg(p_egg uuid)`: verifies membership, `hatches_at <= now()`, `hatched = false`; picks a species by **weighted random** from `pet_species`; inserts a `pets` row (default name = species display name); marks the egg hatched; returns the pet. Randomness must be server-side.
- `feed_pet(p_pet uuid, p_item uuid)`: verifies membership, that `p_item` is an unplaced `food` item in the same room; deletes that item; sets `fullness = least(100, current_fullness_now + food_value)` and `last_fed_at = now()`.
- Mini-games (migration 0013, issue #8). Tables `games` (key, name, kind `score|turn`, `higher_is_better`, `enabled`; one row per game, added by that game's migration), `game_sessions` (one **round**: room, game, server-chosen `seed`, `status` active/finished/expired, `state` jsonb and `turn_user` for turn games, `winner`, `expires_at` 48 h), `game_scores` (one row per person per round, unique `(session_id, user_id)`), `game_rewards` (coins earned per person per room-local day). Clients may only **read** (members of the room; rewards: own rows only); every write is through a function. At most one active round per room and game (partial unique index).
  - `start_game(p_room, p_game)`: member check; marks a stale round expired; returns the active round or creates one. Locks the room row first, so concurrent starts share one round.
  - `submit_score(p_session, p_score, p_details)`: score games only, one score per person per round, rejects finished or expired rounds; pays through `award_game_coins`; finishes the round when both have scored and sets `winner` (null on a tie) according to `higher_is_better`. Returns `{awarded, finished, winner, earned_today}`.
  - `award_game_coins(p_room, p_user)`: internal (not callable by clients). Pays `least(5, 20 - earned_today)` into `rooms.coins` and `game_rewards`, with rooms locked first. 5 coins per finished score, **20 a day per person**, flat for winner and loser (coins belong to the house). Turn games call it when the server finishes a round.
  - Push: `POST /v1/hooks/game-turn` (shared secret) is called by a Database Webhook trigger (`push_hooks.sql`) on `game_scores` insert and on `game_sessions.turn_user` change: "played, your turn to beat it", "finished the round", or "your turn".
  - Scores for score games are reported by the client (a trade-off accepted for a two-person app; the daily cap bounds what cheating could earn). Games where the server can decide the result (turn games, word guess) compute it server-side.
  - **Memory match** (issue #17, migration 0014): a score game, `higher_is_better = false`, score = moves (best possible 8). 16 cards, 8 pairs. The board is dealt from the round's integer seed by `makeBoard` in `src/game/memoryMatch.ts` (mulberry32 plus Fisher-Yates, integer maths only), so both phones deal the same cards; a test pins known boards. Wrong pairs stay up for 0.8 s. The score and `{moves, seconds}` go through `submit_score`. Card art is original 8x8 pixel art in `MemoryMatch.tsx` (see `docs/ASSETS.md`).
  - **Tic-tac-toe** (issue #18, migration 0018): a turn game, `kind = 'turn'`. The starter is X. `ttt_move(session, cell)` checks membership, that the round is active and unexpired, that it is the caller's turn and the cell is empty, then records the move and either hands the turn over or finishes (win line or draw). Both players are paid through `award_game_coins`. Concurrent moves by one player: one wins, the other gets "not your turn". The winning line is stored in `state.line`; `src/game/ticTacToe.ts` mirrors the SQL lines and a test checks parity.
  - **Word guess** (issue #19, migration 0019): per-round secret word, not per calendar day (deviation from the issue, so a round can be replayed on demand). The answer comes from `word_answers` by `word_answer_for(seed)` and never reaches a client until that player's round is over; guesses are scored in the database by `word_pattern` (two-pass duplicate-letter rule) and stored in `word_guesses`, both closed to clients. `word_guess` and `word_state` are the only entry points. Score is guesses used, 7 for a miss, lower is better; the round finishes once both have played. Valid-guess checking is client-side against `VALID_WORDS` (see `docs/ASSETS.md`).
  - UI: `src/features/games` (a registry of game modules, and the Mini-games sheet that handles starting, the result and the scoreboard) opened from a Games button on the Room screen, or by tapping a card table in the room (issue #24: catalogue entries may carry `interaction: { type: 'launch', target: 'games' }`, set for the three dining tables; `src/game/interactions.ts` finds the tapped piece and the scene signals the screen over the bus; client-only, no schema change); `src/data/games.ts` holds the store, the offline queue (scores finished offline are kept in localStorage and sent on reconnect) and the head-to-head and best-score helpers.
- `set_wall_floor(p_room uuid, p_wall text, p_floor text)` is optional; plain updates to `rooms` already work via the column grant.

### 8.4 Quest rewards and streak (database triggers, so clients can't cheat)

```sql
-- Block posts for any date except "today" in the room's timezone.
create or replace function public.quest_post_before() returns trigger
language plpgsql security definer set search_path = public as $$
declare tz text;
begin
  select timezone into tz from rooms where id = new.room_id;
  if new.quest_date <> (now() at time zone tz)::date then
    raise exception 'quest_date must be today in the room timezone';
  end if;
  return new;
end $$;
create trigger quest_post_before_ins before insert on public.quest_posts
  for each row execute function public.quest_post_before();

-- Rewards: +10 coins per post; when BOTH have posted that day: +20 bonus, streak +1,
-- and a +50 bonus every 7th streak day.
create or replace function public.quest_post_after() returns trigger
language plpgsql security definer set search_path = public as $$
declare r public.rooms; done int; new_streak int; bonus int := 10;
begin
  select * into r from rooms where id = new.room_id for update;
  select count(distinct user_id) into done from quest_posts
    where room_id = new.room_id and quest_date = new.quest_date;
  if done = 2 then
    new_streak := case when r.last_streak_date = new.quest_date - 1 then r.streak_count + 1 else 1 end;
    bonus := bonus + 20 + case when new_streak % 7 = 0 then 50 else 0 end;
    update rooms set coins = coins + bonus, streak_count = new_streak,
      best_streak = greatest(r.best_streak, new_streak), last_streak_date = new.quest_date
      where id = new.room_id;
  else
    update rooms set coins = coins + bonus where id = new.room_id;
  end if;
  return new;
end $$;
create trigger quest_post_after_ins after insert on public.quest_posts
  for each row execute function public.quest_post_after();
```

Client-side rule for *displaying* the streak: if `today (room tz) > last_streak_date + 1 day`, show the streak as 0 (it is broken) until the next both-complete day.

### 8.5 Catalog is defined in code, then synced to the DB

- `src/game/catalog.ts` is the **single source of truth**. Each entry: `key`, `kind`, `name`, `price`, `placement`, `footprint`, `blocksWalking`, `sprite` (atlas frame), `starter` (bool), `purchasable`.
- `scripts/generate-catalog-sql.ts` reads it and writes `supabase/seed_catalog.sql` (`insert ... on conflict (key) do update`). Add an npm script `catalog:sync`. The human runs the generated SQL in Supabase after adding items.
- Walls and floors cost 0 and are freely switchable in v1.
- Initial `pet_species` seed: build it from the animals that actually exist in the chosen pet sprite pack (see 18.3, currently inkBubi's 5-animal CC0 sample), plus **colour-variant rows** for extra variety. Suggested weights: common about 70 total, uncommon about 25 total, rare about 5 total. Rows whose sprite doesn't exist yet must not be hatchable.

### 8.6 Realtime and Storage setup

```sql
-- Realtime change feeds (RLS still applies)
alter publication supabase_realtime add table
  public.items, public.pets, public.eggs, public.quest_posts, public.reactions, public.rooms;

-- Private photo bucket. Path convention: {room_id}/{user_id}/{quest_date}-{uuid}.jpg
insert into storage.buckets (id, name, public)
  values ('quest-photos', 'quest-photos', false) on conflict (id) do nothing;

create policy "members read photos" on storage.objects for select to authenticated
  using (bucket_id = 'quest-photos'
         and public.is_room_member(((storage.foldername(name))[1])::uuid));

create policy "members upload own photos" on storage.objects for insert to authenticated
  with check (bucket_id = 'quest-photos'
         and public.is_room_member(((storage.foldername(name))[1])::uuid)
         and (storage.foldername(name))[2] = auth.uid()::text);
```

---

## 9. Realtime design

- One channel per room: `room:{roomId}`.
- **Presence:** each client tracks `{ user_id, display_name, character_key }`. Used for the online dot and for choosing the pet host.
- **Broadcast event `move`:** `{ user_id, x, y, dir, anim, t }`. Send at most ~10 per second, and only when the position/animation changed. Receivers interpolate (lerp) toward the latest target; drop out-of-order packets using `t`.
- **Broadcast event `pets`:** `{ pets: [{id, x, y, anim}], t }` at ~2 Hz from the pet host only.
- **Postgres changes** (subscribe filtered by `room_id`) for `items`, `pets`, `eggs`, `quest_posts`, `reactions`, and the `rooms` row (coins, streak, wall/floor).
- On app launch **and** whenever the app returns to the foreground (`visibilitychange`), re-fetch the full room state, then (re)subscribe. iOS suspends sockets when the PWA is backgrounded, so never assume the connection survived.
- Show a subtle "Reconnecting..." chip when the channel drops; auto-retry with backoff.

---

## 9b. Backend: FastAPI service (Render) and how it fits with Supabase

### 9b.1 Principle: what lives where

| Concern | Lives in |
|---|---|
| Login and sessions | Supabase Auth |
| Data, row-level security, and the coin/streak/purchase logic | Supabase Postgres (RPCs and triggers from Section 8) |
| Live avatar movement, presence, and data-change feeds | Supabase Realtime |
| Photos | Supabase Storage (the client uploads directly) |
| Anything that needs a trusted server, Python, or a secret key: push notifications, scheduled jobs, webhooks, third-party API calls, future mini-game rules | **FastAPI** |

Rules:
1. **Core gameplay must never depend on FastAPI.** Walking, decorating, shopping, posting a quest, reactions, and pets all work with only Supabase. If Render is asleep or down, the app still works; only server extras (push, reminders) are delayed.
2. **Economy logic stays in Postgres** (RPCs and triggers). One source of truth, real transactions. Do not re-implement it in FastAPI.
3. The client calls FastAPI only for extras, sending the user's Supabase access token as `Authorization: Bearer <token>`.

### 9b.2 Layout

```
server/
├─ app/
│  ├─ main.py          (app factory, CORS, routers)
│  ├─ config.py        (pydantic-settings; reads env vars)
│  ├─ auth.py          (verify the Supabase JWT, expose a CurrentUser dependency)
│  ├─ routers/         (health.py, me.py; Phase 7: push.py, hooks.py, jobs.py)
│  ├─ services/        (Supabase admin client, push sender)
│  └─ models.py
├─ tests/
├─ requirements.txt
├─ .env.example
└─ README.md
```

### 9b.3 Endpoints
- `GET /health` and `HEAD /health`: returns `{"status":"ok","version":"<build>"}`. No auth, no database calls, instant. UptimeRobot hits this.
- `GET /v1/me`: requires a Bearer token; returns `{ user_id, email }`. It exists to prove the full auth chain works (Phase 0 acceptance).
- Phase 7: `POST /v1/push/subscribe` and `DELETE /v1/push/subscribe` store or remove the caller's Web Push subscription (table `push_subscriptions`, RLS: own rows only).
- `POST /v1/jobs/fun-nudge` (shared secret, pg_cron hourly): each room has a 25% chance per run of one random message from the pool in `services/fun.py` to one random member, never the same message twice in a row for that person; `{pet}` and `{partner}` are filled from the database and messages needing one are only chosen when it exists (`room_members.last_fun_message` records the last one).
- `POST /v1/jobs/hungry-pets` (shared secret, pg_cron every 30 min): a pet whose current fullness (stored fullness minus `floor(hours since last_fed_at * 4)`, same as `currentFullness` in `src/game/pets.ts`) is below 30 and has `hungry_notified_at` null is claimed (set) and announced to every member, combined into one notification per room; the column is cleared once the pet is no longer hungry. Follow-ups not built yet: rate limits, quiet hours per timezone, per-type opt-out.
- `POST /v1/nudge` (user JWT): body `{kind}` with `kind` one of the preset keys in `services/notify.py` (`thinking`, `miss`, `hug`, `kiss`, `love`, `cheer`, `water`, `photo`, `morning`, `night`; `photo` opens the quests tab). The recipient is the other member of the caller's room, resolved server-side; the wording is fixed server-side. Returns `{sent}` (0 when the partner has no subscription); a Supabase failure is a 502.
- Phase 7: `POST /v1/hooks/quest-posted`, called by a Supabase **Database Webhook** on `quest_posts` insert. Validates a shared-secret header, **answers at once** (`{queued: true}`) and sends in the background (the database waits only a few seconds, and a slow push service used to make that call time out). The partner is sent to the **Quests** tab with "Post yours to see it." if they haven't posted today (the Feed hides the photo until they do), otherwise to the **Feed** with "Come and see." Every send is retried once if it fails and recorded in `notification_log` (migration 0016: kind, user, status `sent`/`gone`/`failed`/`no_subscription`, attempts; written only by the server, no policy lets a signed-in user read it).
- Phase 7: `POST /v1/jobs/daily-reminder`, protected by a shared-secret header and called by a **scheduled GitHub Actions workflow** (cron). Sends "Today's quest is waiting" to whoever hasn't posted yet (room-timezone aware).

Be upfront with the human: in v1 the server is intentionally thin (health, auth check, groundwork). It earns its keep in Phase 7 and in the Backlog (mini-game rules, word lists, anything needing secrets).

### 9b.4 Auth
- Validate the Supabase access token on every `/v1/*` route. Depending on the project, Supabase signs tokens with asymmetric keys (verify via the project's JWKS) or a legacy shared secret. **Check the current Supabase docs and use whatever this project actually uses.** A simple always-correct fallback is to call Supabase's `/auth/v1/user` endpoint with the token (slightly slower).
- Never trust a `user_id` in a request body; use the verified token's subject.
- The Supabase service-role/secret key, if needed at all, exists only as a Render env var, is used only inside `services/`, and is never logged or returned.

### 9b.5 Config and CORS
- Allow only the Vercel production domain (plus `http://localhost:5173` in dev) through a `CORS_ORIGINS` env var. No wildcard origins.
- Env vars (set in the Render dashboard; listed in `server/.env.example`): `SUPABASE_URL`, `SUPABASE_JWKS_URL` (or the equivalent for the current method), `SUPABASE_SERVICE_ROLE_KEY` (only if required), `CORS_ORIGINS`, `WEBHOOK_SECRET`, and from Phase 7 `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`.

### 9b.6 Render free tier + UptimeRobot (put this in the README)
- Free Render web services spin down after 15 minutes without inbound traffic, and the first request afterwards takes about a minute. UptimeRobot's free plan checks every 5 minutes, so a monitor on `/health` keeps the service awake. UptimeRobot's free plan is limited to personal, non-commercial use, which fits this project.
- **Watch the free-hours budget.** A Render workspace gets 750 free instance hours per month, shared across all its free web services. One always-awake service is about 744 hours in a 31-day month, so it just fits. **A second always-awake free service in the same workspace would exceed the budget and suspend all free services until the month resets.** Ask the human what else runs there before enabling the keep-alive.
- Free instances are small (512 MB RAM, a fraction of a CPU). Keep the service light: no heavy image processing, no large in-memory caches.
- Client behaviour for FastAPI calls: 8 second timeout, one retry, a gentle "Waking the server..." hint if slow, and **never** block the room or feed from loading because of it.
- Re-check Render's and UptimeRobot's current free-tier terms when setting up; they change.

---

## 10. Feature specs

### 10.1 Auth and pairing
- **Email + password** only. Do **not** use magic links: on iOS, a magic link opens in Safari, not in the installed PWA, and the PWA's storage is separate, so the user ends up signed in in the wrong place.
- Sign-up collects: display name, email, password.
- After sign-in, if the user has no room, show two options: **Create our room** (shows a 6-character invite code with a copy button) or **Join with a code**.
- After both people have joined, the human should **turn off public sign-ups** in the Supabase dashboard (Auth settings). Add a line about this in the README and show a one-time reminder in Settings once the room has 2 members.
- Suggest to the human they turn off email confirmation for simplicity (two known users), noting that Supabase's default email sending is heavily rate-limited.
- Session must persist across app restarts (supabase-js default storage is fine). Handle token refresh failures by returning to the sign-in screen with a clear message.
- Settings screen: edit display name, accent colour, character; sign out.

### 10.2 Room tab
- Phaser room + HUD: coins, streak (flame icon), partner online dot.
- **Room controls** (issue #42, decision in `docs/ROOM_CONTROLS_DESIGN.md`): at most one pink (primary) button at a time. The **room chip** (`RoomNavigator`, `pixel-chip`) at the top-left shows where you are and opens the rooms list; the **action dock** (`RoomControls`, `.room-dock` with `.pixel-dock` and `.dock-btn`) holds Nudge (only with a partner), Games (only when games ship) and Edit room, bottom-centre above the tab bar and a vertical strip on the right on short landscape screens. In Edit mode `EditOverlay` replaces the dock with quiet toolbar buttons (`.pixel-quiet`) and **Done**, the single pink primary, bottom-right. Accessible names are unchanged (Rooms, Nudge, Games, Edit room, Done). A browser test checks no overlaps, 44px targets and the single primary at 320, 390, 430 and landscape sizes on both engines.
- Loading state: pixel-style skeleton, never a blank white flash.
- Show a toast when the partner does something notable (posts a quest, buys a pet), via the realtime feeds.

### 10.3 Decorating, inventory and shop
- **Shop sheet** (tabs: Furniture, Decor, Walls, Floors, Food, Eggs). Cards show sprite, name, price in coins, and a Buy button (disabled with reason if not enough coins). Buying calls `buy_item` / `buy_egg`.
- **Inventory sheet:** unplaced items (grouped by item key with counts). Tap to place. Bought furniture and decor also has a **Sell** button: `sell_item` deletes the stored item and returns its refund atomically (full `purchase_price` in the first week, then 1 coin less per full week, minimum half of it rounded up; a free starter piece, with `purchase_price` 0, sells for its full Shop price (migration 0024)).
- Wall and floor selectors apply immediately for both players.
- Starter state: 200 coins and a few free starter pieces already placed (bed/sofa/table/plant-style items, depending on the pack).

### 10.4 Daily photo quests and feed
- **No daily prompt (changed after the first build):** people post any photo from their day. `quest_posts.prompt_key` stays in the schema (defaults to `free`); the 30-prompt list was removed.
  1. Your breakfast (or first snack)  2. Your view right now  3. Something that made you smile today  4. Your commute or walk  5. Something blue  6. Your desk or workspace  7. What you're drinking  8. Your shoes today  9. The sky  10. Something you're reading or watching  11. A cozy corner  12. Something green  13. Your hands doing something  14. A snack you're craving  15. The messiest spot near you  16. Something you're grateful for  17. Your lunch  18. A shadow or reflection  19. Something old  20. Something that reminds you of us  21. Your outfit  22. A tiny thing you noticed  23. What's in your bag  24. Something yellow  25. Where you're sitting  26. Something you made  27. A sign or poster  28. Your evening  29. Something round  30. Your favourite object nearby
- **Capture:** `<input type="file" accept="image/*" capture="environment">`. On iOS this offers camera or library. Optional caption (max 200 chars).
- **Image pipeline (client-side, before upload):**
  1. Decode with `createImageBitmap(file, { imageOrientation: 'from-image' })` so EXIF rotation is respected.
  2. Draw to a canvas (smoothing set to high, and halved in steps while the source is more than twice the target), export **three JPEGs**: the **full** photo (longest edge 1600px, quality 0.85), the **feed** image (1080px, 0.85, sized for a phone card at 3x) and a **thumbnail** (400px, 0.7) shown blurred behind the feed image while it loads. Re-encoding through a canvas also strips EXIF/location metadata. The sizes live in `PHOTO_VARIANTS` in `src/lib/image.ts`. Estimated storage is about 0.7 to 1 MB per post.
  3. `quest_posts.feed_path` is the feed image (migration 0015); posts from before it have `feed_path` null and the app falls back to `photo_path`. The storage delete policy treats all three paths as belonging to a post.
  4. Upload all three to `quest-photos` at `{room_id}/{user_id}/{quest_date}-{uuid}.jpg`, `-feed.jpg` and `-thumb.jpg`. If any upload or the insert fails, all three are removed.
  5. Insert the `quest_posts` row. The DB trigger awards coins/streak. Show a small coin-gain animation and refresh the HUD from the realtime `rooms` update.
- **Display:** photos load through **signed URLs** (about 1 hour expiry), requested in batches and cached in memory. Show blur/skeleton placeholders.
- **Feed tab:** reverse-chronological list of posts from both people, grouped by day. Each post: photo (the feed image, over the blurred thumbnail while it loads; a gallery on tap), prompt, caption, who/when, and a reaction summary with one **React** button that opens the tray (❤️ 😂 😮 🥹 🔥; one reaction per person per post, tap again to remove; you cannot react to your own post).
- **Photo gallery** (`PhotoGallery.tsx`, owned by the Feed over the visible posts, newest first): horizontal scroll-snap swipe between photos, pinch zoom and pan, a Zoom button, swipe down to close, tap toggles the controls, double tap sends a heart (set, never removed), a bottom reaction bar and who/when/caption, the position (n / total), neighbour photos signed and preloaded with the feed image shown at once under the full photo, page scroll locked, focus handed back on close, keys heard on the whole window. The gesture maths is in `src/lib/gestures.ts`. Posts are kept newest first by `byNewest` wherever one is added, so the order never depends on arrival time. **Save** (issue #53): a header button saves the full-size photo on screen with `savePhoto` (`src/lib/savePhoto.ts`): the photo is fetched from its signed URL and, where `navigator.canShare({files})` allows, handed to the system share sheet (iOS and Android: Save Image puts it in Photos); a refused share falls back to a download, closing the sheet (`AbortError`) is not an error, and anywhere else it downloads `pocket-home-<date>-<author>.jpg` via a temporary link. It needs a connection and is disabled offline.
- **House name** (issue #36, migration 0017): `rooms.name` is trimmed and must be 1 to 40 characters with no control characters (a trigger and a check constraint); either member can rename it from Settings (`RenameHouse`, `renameHouse` in `src/data/house.ts`) and the other person's screen follows through the live room update.
- **Today card** at the top of the Quests tab: today's prompt, your status, partner's status ("waiting for you" / "posted"), current streak.
- Config flag `REVEAL_AFTER_POSTING` (default `false`): when `true`, you can only see your partner's photo for today after posting your own.
- Up to 5 posts per person per day (DB-enforced, changed after the first build). Only a person's first post of the day earns coins and counts toward the streak; the partner is notified for the first one only.

### 10.3b Coins (summary of economy)
- Start: 200 coins. Quest post: +10 each. Both post same day: +20 bonus. Every 7th streak day: +50.
- Prices follow per-class bands (indoor: furniture 15 to 180, floor decor 20 to 45, rugs 25 to 60, wall decor 25 to 60, food 5 to 12, egg 50). **Garden items are about 20% cheaper** (the garden is optional). New areas are free and unlocked; the coin cost is the furniture inside. Wall and floor themes are free.
- Cosy time pays 2 coins into the shared wallet each time you and your partner have stayed on the same piece of furniture for about 30 seconds, at most 3 times a day per person (`claim_cosy_time`, migration 0028; `COSY` in `economy.ts`, kept in step by a test). A claim is also refused within 25 seconds of the same person's last one, and in a one-member house. The day is the room's local day. At most 12 coins a day for the house, so it is deliberately left out of the income model's scenarios. The server cannot see that two people were really seated together (poses are client-side presence), so a modified client could claim; the amount and cap make that nearly worthless.
- Mini-games pay 5 coins for each round you play (win or lose), capped at 20 coins a day per person (`award_game_coins`, migration 0013; a test keeps the numbers in step). At the cap they are about 46% of a devoted couple's income.
- Checked against the real catalogue after #49: 146 placeable items averaging 56.5 coins, 8,255 coins to own everything (about 93 days devoted, 177 typical, 332 casual).
- The numbers live in `src/game/economy.ts` and are modelled in `src/game/economyModel.ts` (`npm run economy`); `docs/ECONOMY.md` explains how to price a new item. Tests keep the reward numbers in step with the database and fail if a catalogue item leaves its band.
- There is no real money anywhere in this app.

### 10.5 Pets
- Eggs: buy in the shop; the egg appears in a small "Nursery" area of the Pets tab with a countdown; when ready, tap **Hatch** (calls `hatch_egg`) for a reveal animation and a rarity-coloured badge.
- Pets: name (editable), species, rarity, fullness bar. Fullness decays by about 4 percent per hour, computed client-side from `fullness` and `last_fed_at`. **Pets never die or run away**; low fullness only changes their mood sprite/emote.
- Feeding: pick a food item from inventory ("fridge") and call `feed_pet`.
- Pets wander in the room per Section 7.5.

### 10.6 Avatar (v1 minimal)
- Pick one of the available **pre-made character sprites** + an accent colour + display name. Layered outfit/hair customization is in the Backlog.

### 10.7 Settings
- Profile, accent colour, character, sign out, "Install this app" help (iOS instructions: Share, then Add to Home Screen), app version, sound on/off (currently defaults on; preserve the saved choice), reduced-motion override.

---

## 11. PWA specification

- `vite-plugin-pwa` with `registerType: 'prompt'` (do not auto-reload mid-session). When a new version is available, show a non-blocking banner: **"Update available. Tap to refresh."**
- **Manifest:** `name`, `short_name` (<= 12 chars), `start_url: '/'`, `scope: '/'`, `display: 'standalone'`, `orientation: 'portrait'` preferred (do not hard-lock; desktop must work), `theme_color` and `background_color` = `dusk`, icons 192, 512, and a **maskable** 512.
- **iOS tags in `index.html`:** `apple-touch-icon` (180x180), `apple-mobile-web-app-capable`, `apple-mobile-web-app-status-bar-style` (`black-translucent`), `apple-mobile-web-app-title`, `viewport-fit=cover`.
- Generate simple placeholder icons (pixel heart or house) so the build works; the human may replace them.
- **Caching:** precache the app shell and game assets. Do **not** cache Supabase auth or API calls. Photos are not cached for offline in v1.
- **Offline behaviour:** the app opens without signal, shows the last cached room snapshot (idb-keyval), a clear "You're offline" banner, and disables actions that need the network. No offline write queue in v1.
- Add an in-app "Add to Home Screen" hint screen for iOS Safari users who are not yet in standalone mode (`navigator.standalone` / `display-mode: standalone` check).

---

## 12. iOS PWA gotchas (build with these in mind)

- Storage and sessions in the installed PWA are **separate from Safari**. The human must sign in again inside the installed app.
- **Audio** can be blocked until a user gesture. Unlock/resume through eligible user gestures and preserve the saved sound choice (currently on by default). Issue #3 will harden mute/background/voice handling; do not infer audible iPhone behaviour from mocked tests alone.
- **No haptics** (Vibration API unsupported on iOS). Use visual feedback instead.
- Backgrounded PWAs are suspended: sockets die. Re-sync on `visibilitychange` (Section 9).
- iOS may evict site data if the app is unused for a long time. Anything important lives in Supabase; local storage is only a cache.
- Input zoom: keep input font-size >= 16px.
- Keyboard overlays the viewport: when a text field is focused inside a bottom sheet, make sure the field stays visible (`visualViewport` handling or `scrollIntoView`).
- Web push on iOS only works for installed PWAs and is less reliable than native; it is planned for Phase 7 via the FastAPI service, not v1.

---

## 13. Security checklist (Claude Code must verify before declaring done)

- [ ] RLS enabled on every table, with policies as in 8.2. Test that a **third test user** cannot read or write the room's data, photos, or storage objects.
- [ ] Only the `anon`/publishable key is in the client. No `service_role`/secret key anywhere in the repo, build, or logs.
- [ ] Clients cannot change `coins`, `streak_*`, `invite_code`, or buy items without paying (verify via column grants and RPCs).
- [ ] Storage bucket is private; photos accessible only by room members via signed URLs.
- [ ] Invite codes are only usable while the room has fewer than 2 members.
- [ ] No user-supplied HTML is ever rendered unescaped (captions, names, pet names).
- [ ] `.env.local`, `server/.env`, and `art/raw/` are git-ignored.
- [ ] FastAPI: every `/v1/*` route (except webhook/job routes with their shared secret) requires a verified Supabase token; CORS is restricted to the real origins; secrets exist only in the Render dashboard; no secret appears in logs or responses.
- [ ] The shared-secret comparison for webhook/job routes uses a constant-time compare, and the secret is rotated if ever exposed.
- [ ] Turning FastAPI off entirely does not break any core feature (test this explicitly).

---

## 14. Deployment

### Frontend: Vercel
- Import the **private** GitHub repo into Vercel (Hobby plan: free for personal, non-commercial use; confirm current terms and that private repos are allowed).
- Build command `npm run build`, output `dist`. Base path is `/` (no sub-path). Add `vercel.json` with an SPA rewrite so deep links work, and a header so `sw.js` and the manifest are served with `Cache-Control: no-cache`.
- Vercel project env vars: `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_ROOM_TIMEZONE`, `VITE_API_BASE_URL`. These end up in the public JS bundle by design; Row Level Security protects the data.
- Every push to `main` deploys production; branches get preview URLs. Previews only need to be added to the server's CORS list if you test server endpoints from them.
- In the Supabase dashboard (Auth settings) set the Site URL to the Vercel production URL.

### Backend: Render (FastAPI)
- Create a Render **Web Service** from the repo: root directory `server/`, build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check path `/health`, **Free** instance type. Set env vars in the dashboard only.
- **UptimeRobot:** an HTTP(s) monitor on `https://<service>.onrender.com/health`, 5-minute interval, with alerts emailed to the humans. See 9b.6 for the free-hours caveat.
- Auto-deploy on push to `main`.

### CI (GitHub Actions)
- On pull requests and `main`: web lint, type-check, unit tests, build; server `ruff` and `pytest`.
- Phase 7: a scheduled (cron) workflow that calls `POST /v1/jobs/daily-reminder` with the shared secret stored in GitHub Actions secrets.
- Optional, ask the human first: a weekly lightweight read request to Supabase so the free project isn't paused for inactivity.

### Supabase free tier
- Free projects can be paused after a period of inactivity and have storage and database limits. Check the current limits in Supabase's docs and write them into the README.

---

## 15. Build phases and acceptance criteria

### Phase 0: Skeleton, PWA, deploy (web + server)
**Build:** Vite + React + TS project, Tailwind, tokens, fonts, ESLint/Prettier, Vitest; responsive app shell with placeholder tabs (bottom bar on phone, rail on desktop); PWA manifest + service worker + update banner + iOS install hint; Supabase client wired to env vars with a connection check; **FastAPI skeleton in `server/` with `/health`, `/v1/me`, CORS, and JWT verification (Section 9b)**; deploy the web app to Vercel and the server to Render; set up the UptimeRobot monitor; CI workflow; `CLAUDE.md`, `README.md`, `docs/ASSETS.md`.
**Done when:** the live Vercel URL opens on a laptop and on an iPhone; it installs via Add to Home Screen with the right icon and name; the shell fills the screen with no body scroll and correct safe areas; pushing a change shows the "Update available" banner; the Supabase connection check passes; **a signed-in test call from the web app to `GET /v1/me` on Render returns the user id; `/health` is green in UptimeRobot; and stopping the server does not break any web-app screen.**

### Phase 1: Database, auth, pairing
**Build:** run migration; sign up/in/out; create-room and join-with-code flow; profile editing; seed catalog and species.
**Done when:** Person A creates a room and gets a code; Person B (on a different device) joins; a third account cannot join; both see each other's names; RLS test (13) passes.

### Phase 2: Room engine + live avatars
**Build:** Phaser scene with wall/floor tiles, placeholder or pack sprites, grid, collision; tap-to-walk with A*; WASD on desktop; responsive scaling; presence + broadcast; remote avatar interpolation; online dot; foreground re-sync.
**Done when:** two devices see each other's avatar moving live with smooth motion and no visible lag spikes on normal Wi-Fi; resizing/rotating re-fits crisply; background then foreground the iPhone app and it recovers without a manual reload.

### Phase 3: Decorating, shop, coins
**Build:** `catalog.ts` + sync script; shop and inventory sheets; `buy_item`; edit mode with drag/snap/flip/store and valid/invalid ghost; walls/floors; realtime item sync; pathfinding updates when furniture changes.
**Done when:** buying deducts coins atomically (and fails cleanly when broke); placing/moving/storing items appears on the partner's screen within about a second; overlapping or out-of-bounds placement is blocked; no layout can leave an avatar unable to move.

### Phase 4: Quests, photos, feed, streak
**Build:** prompts, Today card, capture + compress + upload, feed, signed-URL loading, viewer, reactions, DB triggers, streak display.
**Done when:** each person can post once per day; coins/streak update correctly (verify the both-posted bonus and the 7-day bonus with unit tests of the streak logic and a manual test using a temporarily shifted date); photos are rotated correctly on iPhone, are under ~500KB typical, and are not accessible without membership.

### Phase 5: Pets
**Build:** pet species/sprites, `buy_egg`/`hatch_egg`/`feed_pet`, Nursery + Pets tab, wandering pets with host-based sync, mood/emote states.
**Done when:** hatching is server-random and weighted; both people see the same pets moving in roughly the same places; feeding works and fullness decays as specified; pets never disappear or die.

### Phase 6: Polish
**Build:** avatar picker; optional sound effects (off by default, unlocked by first tap); offline snapshot + banner; accessibility pass (focus, contrast, reduced motion); empty/error/loading states everywhere; performance pass (target a steady 60 FPS on the older of the two iPhones); README finalised with "how to add furniture / pets / prompts / change colours".
**Done when:** the full flow works end to end on two real iPhones installed from Add to Home Screen, plus a Windows browser and a Mac browser.

### Phase 7: Push notifications and reminders via FastAPI (recommended after Phase 6)
**Build:** service-worker push handling; permission prompt only after a user tap (and only when installed to the home screen on iPhone); `push_subscriptions` table + RLS; FastAPI `push` router, `quest-posted` webhook (Supabase Database Webhook), and `daily-reminder` job (scheduled GitHub Actions cron); VAPID keys generated once, with the **private key only in Render env vars** (never in the repo).
**Done when:** posting a quest sends the partner a notification within a few seconds; the daily reminder arrives only for people who haven't posted; unsubscribing works; and push failures never break posting. Treat iOS push as best-effort and say so in the README.

---

## 16. Testing

- **Unit tests (Vitest):** streak calculation helper (mirror of the DB logic), daily prompt selection by date/timezone (including DST/timezone edge cases), fullness decay, grid placement validation (bounds, overlap, wall vs floor, rug rule), pathfinding grid building, image resize dimension maths.
- **Manual two-device checklist** in `docs/TESTING.md`: sign-up/pairing; live movement; decorate sync; buy with insufficient coins; post quest (both people, same day); photo orientation from iPhone camera; reactions; hatch + feed; background/foreground recovery; offline open; update banner; install on iPhone and on desktop.
- Add a simple dev-only debug overlay (FPS, ping estimate, connection state) toggled with a hidden gesture or a `?debug=1` URL parameter.

---

## 17. Backlog (not in v1; design so these slot in later)

- **Mini-games:** Tic-Tac-Toe first (shared state in a `games` table or Broadcast), then Gomoku, Draw & Guess, Wordle-style. Word lists, answer checking, and move validation are good candidates for FastAPI.
- **Layered avatar customization** (hair, outfit, accessories) and a gacha-style unlock system using coins only.
- **Shared whiteboard** (`room_notes` table, simple text/drawing).
- **Emotes** (tap your avatar to show a speech-bubble emoji) and quick reactions to the partner in-room.
- **Web push notifications** (Phase 7).
- **Wrap with Capacitor** for a real iOS app and widgets, only if the human later decides to pay for an Apple developer account.
- **Seasonal events** (e.g. Halloween costume/decor sets).
- **Her-requested customizations:** themes, custom pixel art she draws on her PC (document the exact sprite size/format and a one-page guide for adding a drawn item to `catalog.ts`).

---

## 18. Assets and licensing (art plan, already researched)

The human downloads the packs by hand (itch.io needs a manual click; Claude Code cannot fetch from itch.io). **Do not substitute other packs without asking the human.** The picks below were chosen for: top-down 3/4 view, 16x16 tile size, coverage of rooms/furniture/characters/pets, and clear licences. The preview images were **not** reviewed when this list was made, so the human should glance at each page's screenshots before downloading and tell Claude Code if the style doesn't feel right.

**Tile size for everything: 16x16.** Set `TILE_SIZE = 16`.

### 18.1 Primary: rooms, furniture, characters
**Modern Interiors - RPG Tileset [16x16] by LimeZu** (limezu.itch.io/moderninteriors)
- The **free version** contains roughly 3% of the full asset: 9 floors, 8 wallpapers, generic home interiors, classroom interiors, and 4 animated characters. Its licence allows **private/testing use only**.
- The **full version** is pay-what-you-want with a small minimum (about $1.50 when checked; the human should verify the current price). Its licence allows use in commercial or non-commercial projects, requires credit linking to LimeZu's itch.io page, and forbids reselling or redistributing the asset.
- **Plan:** prototype on localhost with the free version. The human buys the full version **before the first public deploy**, because the free licence is private-use-only and the full pack has far more furniture for the shop.
- Credit in Settings > Credits: "Art by LimeZu (limezu.itch.io)".

### 18.2 Free fallback and filler (CC0, no licence worries)
- **Kenney "Roguelike Indoor pack"** (on OpenGameArt): about 480 16x16 sprites including kitchen pieces, tables, chairs, sofas, and more. CC0; credit optional.
- **Kenney "Roguelike/RPG pack"** (1,700+ 16x16 tiles, on OpenGameArt): floors, walls, doors, windows, beds, bookcases, plus UI elements. CC0.
- Use these if the human doesn't want to pay, or to fill gaps. The style is plainer and more dungeon-flavoured than LimeZu's, so mix carefully and tell the human if it clashes.

### 18.3 Pets (16x16, 4-direction top-down)

**Correction after verification:** an earlier version of this spec assumed a free "Pixel-art <animal> sprite pack" series on itch.io. That was wrong: those packs are paid (roughly $9.59 to $15.99) and at least some are probably side-view, not top-down. Do **not** use them.

- **Primary (verified): inkBubi's free sample "[Free Sample] 16x16 Pixel Forest Animal Pack - Top-down RPG Style"** (opengameart.org/node/185579). **CC0.** 5 animals, each with idle and run animations in 4 directions, delivered as a sprite sheet plus individual frames and a `duration.txt` with suggested frame timings. It matches our tile size and camera angle. Read what the 5 animals actually are and build the species list from them (the human has seen at least a fox and a frog).
- **Make the 5 animals feel like more than 5 pets:** generate **colour variants** (palette swaps or tints) as extra `pet_species` rows, with the rarer variants hatching less often. CC0 permits modification. Keep this as an asset-script step so it can be redone.
- **Slimes, eggs, and any other missing creature:** generate simple placeholder sprites in code and tell the human what to look for.
- **Optional later, if she wants cats and dogs (neither is verified as a good match; confirm size, style, and licence on the page first):**
  - **[LPC] Cats and Dogs** by bluecarrot16 (opengameart.org/node/69399): top-down walk animations in 4 directions plus sleeping/eating extras. Licence is **CC-BY 3.0 / GPL**, so **credit and a link are required**. It is in the Liberated Pixel Cup style, which is likely a larger scale than 16x16 (verify), so it may not match our art without rescaling.
  - **Top-Down Pixel Pet Bundle** by Revouger (itch.io, 32x32, about $8): personal and commercial use allowed, credit not required, no redistribution. Different tile size; scale the 16px art by an integer factor to match, or only use it if the human accepts a mixed look.
  - **PixelatedThunder "2D Pixel Animal Character Sprites"** (itch.io): 16x16 top-down, 4 directions, CC BY 4.0 (credit required). Only 2 characters so far and the free download is a single non-animated sample frame, so check what is actually obtainable before relying on it.
- Do not use side-view animal sheets (for example Cough-E's Dog/Wolf spritesheet is for a side-scroller).

### 18.4 Everything else
- **Coins, food, egg icons, UI frames:** draw simple placeholders in code/CSS first. Optionally look for CC0 icon packs (for example from Kenney) later and record them.
- **Fonts:** Pixelify Sans (or a similar open-licence pixel font) via `@fontsource`; list in credits.

### 18.5 Licence hygiene (important)
- Keep the **GitHub repo private**. Raw packs must **never** be committed (`art/raw/` stays git-ignored). Processed atlases in `public/assets/` ship only inside the deployed app.
- `docs/ASSETS.md`: for every pack, record name, author, URL, a summary of the licence, price paid, whether credit is required, and which files are used.
- Add a **Credits** screen in Settings listing required attributions.
- Write a small processing script (documented in the README) that turns raw sheets into optimised atlases in `public/assets/`; keep the initial download to a few MB.
- If any pack's licence turns out to conflict with deployment, stop and tell the human.

---

## 19. Definition of done (whole project)

- Frontend live on Vercel and FastAPI live on Render (kept awake by UptimeRobot); installed on both iPhones as a PWA; works in Windows and Mac browsers.
- All Phase 0 to 6 acceptance criteria met; security checklist (Section 13) fully ticked.
- README explains: setup from scratch, env vars, Supabase setup (run SQL, buckets, turn off sign-ups), deploy, how to add furniture/pets/prompts, how to update the app, and known limitations (PWA/iOS notes, free-tier limits).
- Everything committed and tagged; no secrets in git history.

---

## 20. First message to the human (Claude Code: say this, then begin Phase 0)

1. Confirm you've read the spec and summarise the plan in five lines.
2. List any blank values from Section 3.1 you still need.
3. Confirm the GitHub repo is **private**, and that Vercel, Render, and UptimeRobot accounts exist. Ask **what else is already running in the Render workspace** (see the free-hours warning in 9b.6).
4. Remind the human to: create the Supabase project; save Peeps screenshots to `docs/reference/`; and download the art in Section 18 into `art/raw/` (start with the free LimeZu Modern Interiors pack and the pet packs, and check the preview images first).
5. Then start Phase 0.
