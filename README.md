# Pocket Home

*A tiny home for two, in your pocket.* A private pixel-art room for exactly two people: walk around together, decorate, look after pets, and swap a photo every day. It's a PWA, so it installs on an iPhone home screen and also works in a desktop browser.

**New here? Read [docs/GUIDE.md](docs/GUIDE.md)** for every feature, flow, coin rule and option. The same guide is inside the app under Settings, "How Pocket Home works".

## Layout

- `frontend/`: the React + Phaser PWA (Vite). `src/game` is the room engine, `src/features` the screens, `src/data` Supabase and realtime.
- `backend/`: the FastAPI service (`backend/pocket_home`) and everything Supabase (`backend/supabase`: migrations, seed, SQL tests).
- `docs/`: [GUIDE.md](docs/GUIDE.md) (user guide), [TESTING.md](docs/TESTING.md), [ASSETS.md](docs/ASSETS.md) (art licences), `STYLE_NOTES.md`.
- `art/raw/` (git-ignored): original downloaded art packs. `PROJECT_SPEC.md`: the original brief.

## Set up from scratch

Use Node 22.22.2 (pinned in `.nvmrc`) and Python 3.11+. The scratch database tests
and browser tests need a running Docker engine. Browser tests use disposable local
Supabase services and Playwright's Chromium/WebKit binaries; see
[testing instructions](docs/TESTING.md). No personal Supabase project is needed for tests.

1. **Supabase.** Create a free project. In the SQL Editor run, in filename order, everything in `backend/supabase/migrations/` (currently through `0020_pet_interactions.sql`) and then `backend/supabase/seed_catalog.sql`. Apply the complete 0011 file in one transaction; see [the database/operator notes](docs/ISSUE_1_PHASE_2_DATABASE.md). Its expansion switch defaults off until the area-aware client is ready.
   - Authentication: for two known users, turn off "Confirm email" (the default email sending is heavily rate-limited).
   - When you are both signed in, turn off public sign-ups (Authentication, Sign In / Providers).
2. **Environment files** (all git-ignored):
   - `frontend/.env.local` from `frontend/.env.example`: `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` (the publishable key), `VITE_ROOM_TIMEZONE`, `VITE_API_BASE_URL`.
   - `backend/.env` from `backend/.env.example` (see `backend/README.md`).
   - Never put a Supabase `secret`/`service_role` key in the app, the repo, or a chat.
3. **Run the app.**
   ```
   cd frontend && npm install && npm run dev      # http://localhost:5173
   cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   .venv/bin/uvicorn pocket_home.main:app --reload # optional: only needed for server extras
   ```
4. **Create your room.** Sign up, tap Create our room, share the invite code. The other person signs up and joins.

The core app needs only Supabase. The FastAPI server is for extras (push notifications and the daily reminder); the app works with it switched off.

## Everyday commands (in `frontend/`)

| Command | What it does |
|---|---|
| `npm run dev` | start the app locally |
| `npm test` | unit tests (logic, catalog, guide accuracy) |
| `npm run test:coverage` | Node + DOM tests with coverage for all frontend source files |
| `npm run e2e` | Isolated Chromium/WebKit journeys with disposable Supabase, realtime and production offline checks; automatic fixture cleanup |
| `npm run test:db` | the security and economy rules against a scratch Postgres in Docker |
| `npm run lint` / `npm run typecheck` / `npm run build` | quality gates (CI runs these) |
| `npm run catalog:sync` | regenerate `seed_catalog.sql` and the price tables in the guide from `catalog.ts` |

Testing work is tracked in [docs/TESTING_PHASES.md](docs/TESTING_PHASES.md).
See [docs/TESTING.md](docs/TESTING.md) for setup, backend checks and test conventions.

## How to change things

- **Add furniture:** add an entry to `frontend/src/game/catalog.ts` (key, name, price, placement, footprint, and a sprite rectangle in `public/assets/limezu/interiors.png`). Then `npm run catalog:sync` and run the generated `backend/supabase/seed_catalog.sql` in Supabase. `npm test` checks the catalog and the guide.
- **Interactive object art/audio:** the three original TV/player/piano assets are prepared by `frontend/scripts/build-object-assets.py` using the existing art environment. Use `--check` to verify byte-for-byte output; run `npm run catalog:sync` after catalogue edits. See the [media implementation/review notes](docs/ISSUE_22_PHASE_4_MEDIA.md) for controls, provenance and test limits.

- **Add a pet:** add per-frame art (or a colour variant in `frontend/scripts/process_pets.py`), run `python3 -I scripts/process_pets.py`, add the species to `SPECIES` in `src/game/pets.ts` and to the `pet_species` seed, and make its row `hatchable`. `npm test` checks the two lists agree.
- **Change colours:** the palette is a set of CSS variables at the top of `frontend/src/styles/index.css`. A test checks text contrast stays readable.
- **Change the guide:** edit `docs/GUIDE.md`. It is shown in the app and on GitHub. The price tables between the `CATALOG` markers are generated.
- **Sound and motion:** on by default; each person can change them in Settings. The sounds are tiny synthesized beeps in `frontend/src/lib/sound.ts`.
- **Hide a partner's photo until you post yours:** `REVEAL_AFTER_POSTING` in `frontend/src/lib/flags.ts` (currently `true`). It is a display rule in the app, not enforced by the database.

## Push notifications (Phase 7)

Two notifications: "your partner posted" and a once-a-day "quest is waiting" reminder (only for people who haven't posted). Posting never depends on them.

- **Subscribe:** Settings → Notifications → on. The service worker (`frontend/public/push-sw.js`, loaded by the generated one) shows the notification; the app saves the device in `push_subscriptions` through `POST /v1/push/subscribe` (own rows only, RLS).
- **Partner posted:** a database trigger on `quest_posts` calls `POST /v1/hooks/quest-posted` through `pg_net`. It is fire-and-forget and swallows errors, so a sleeping server can't fail a post.
- **Daily reminder:** `pg_cron` calls `POST /v1/jobs/daily-reminder` every 15 minutes, and the server only acts during each house's own reminder hour (`POCKET_REMINDER_HOUR`, default 23 = 11pm in the house's time zone). The server skips anyone who posted and reminds each room at most once per local day (`rooms.last_reminder_date`).
- **Secrets:** both calls carry a shared `x-webhook-secret` header. The VAPID **private** key and the Supabase **secret** key live only in `backend/.env` locally and in the host's env vars when deployed. All server env vars carry a `POCKET_` prefix (e.g. `POCKET_VAPID_PRIVATE_KEY`) because the server is co-hosted inside another app. The public VAPID key is `VITE_VAPID_PUBLIC_KEY` in the frontend.
- **Keys:** generate a new VAPID pair with `py_vapid` (see `backend/README.md`). Changing the public key invalidates existing subscriptions; people just turn notifications on again.
- **At deploy time:** fill in the two placeholders in `backend/supabase/push_hooks.sql` and run it once in the SQL Editor (never commit it filled in).

## Deployment

**Frontend (Vercel).** Import the GitHub repo, set **Root Directory** to `frontend` (framework: Vite; build `npm run build`; output `dist`). Environment variables: `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_ROOM_TIMEZONE`, `VITE_VAPID_PUBLIC_KEY`, and `VITE_API_BASE_URL` (the server URL below, ending in `/pocket`, no trailing slash). Redeploy after changing any of them.

**Server (co-hosted on the existing Render service).** The server is a normal Python package (`backend/pocket_home`, with `backend/pyproject.toml`) that the `ai-digest` repo vendors with `git subtree` at `vendor/pocket-home` and mounts at **`/pocket`**, like its other sibling services. Health: `GET /pocket/health`. Render env vars: `POCKET_SUPABASE_URL`, `POCKET_SUPABASE_ANON_KEY`, `POCKET_SUPABASE_SERVICE_ROLE_KEY` (secret), `POCKET_WEBHOOK_SECRET`, `POCKET_VAPID_PUBLIC_KEY`, `POCKET_VAPID_PRIVATE_KEY` (secret), `POCKET_VAPID_SUBJECT`, `POCKET_CORS_ORIGINS` (your Vercel address). To update it after changing `backend/`: push here, then in the `ai-digest` repo run
`git subtree pull --prefix=vendor/pocket-home https://github.com/suryaansh2002/pocket-home.git main --squash` and push.

**Then:** run `backend/supabase/push_hooks.sql` once (with `<SERVER_URL>` = `https://<your render domain>/pocket`), and keep your existing uptime monitor on the Render service's `/health` so it stays awake.

## Updating the app

Push to `main`. Each phone shows a bar, "Update available. Tap to refresh.", when a new version is ready; it never reloads mid-session. Database changes are new files in `backend/supabase/migrations/` run in the SQL Editor.

## Known limitations

- **iPhone PWA:** install is Safari, Share, Add to Home Screen, Add (iOS has no install prompt) and needs the deployed HTTPS address. The installed app has its own storage, so you sign in again there. iOS suspends the app in the background, so it reconnects when you return. There is no vibration. Sound starts after your first tap.
- **Art licence:** the room and character art is the *free* LimeZu pack, which is **non-commercial only**. Keep the repo private and buy the full pack before anything public.
- **Supabase free tier:** about 1 GB of photos, 5 GB of traffic a month, and a project that pauses after a week of inactivity.
- **Placement rules** (no overlap, no trapping) are enforced in the app, not in the database. Fine for two trusted people, not tamper-proof.
- **No deleting posts** yet.
- **Push notifications** are best-effort on iPhone (installed app only, and iOS can delay or drop them). They also need the server awake or the UptimeRobot keep-alive: if it's asleep, the nudge is late, never the post.
- **Performance:** built to stay light (small sprites, one canvas), but not yet measured on real phones. Add `?debug=1` to the address to see FPS and ping.
- Deployment: see the next section.
