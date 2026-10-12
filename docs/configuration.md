# Configuration

Settings live in three places:

| Where | What | Changed by |
|---|---|---|
| **Environment** (`.env` / host env vars) | Connections and secrets: Mongo, encryption key, Telegram, LLM key | Editing `.env`, or the host's dashboard |
| **`profile.yaml`** → Mongo `config` doc | Your profile, targets, limits, bot behaviour | `scripts/seed_profile.py` (overwrites everything) |
| **Telegram** → the same Mongo doc | Individual settings | `/autoapply set …` (reverted by the next seed) |

## Environment variables

Every `AUTOAPPLY_*` variable also accepts the un-prefixed name shown, so a
host app's existing variables work unchanged. Real environment variables
override `.env`. `.env` is read from the working directory and from the repo
root.

| Variable | Also accepted | Default | Purpose |
|---|---|---|---|
| `AUTOAPPLY_MONGO_URL` | `MONGO_URL` | — | MongoDB connection string. **Must be the same** on the Mac and the host. |
| `AUTOAPPLY_APP_ENV` | `APP_ENV` | `dev` | `prod` selects `AUTOAPPLY_MONGO_DB`, anything else selects `AUTOAPPLY_MONGO_DB_DEV`. |
| `AUTOAPPLY_MONGO_DB` | — | `autoapply` | Database when `APP_ENV=prod`. |
| `AUTOAPPLY_MONGO_DB_DEV` | — | `autoapply_dev` | Database otherwise. |
| `AUTOAPPLY_ENCRYPTION_KEY` | — | — | Fernet key encrypting the LLM key and session cookies in Mongo. **Identical everywhere; never regenerate** once data exists. |
| `AUTOAPPLY_TELEGRAM_BOT_TOKEN` | `TODO_TELEGRAM_BOT_TOKEN` | — | The bot that carries `/autoapply` and sends you messages. |
| `AUTOAPPLY_OWNER_CHAT_ID` | `TODO_OWNER_USER_ID` | `0` | Your Telegram user id: the **only** account allowed. `0` = nobody (fails closed). |
| `AUTOAPPLY_GROQ_API_KEY` | `GROQ_API_KEY` | — | Read by `scripts/seed_profile.py` and stored encrypted. |
| `AUTOAPPLY_API_KEY` | — | — | Bearer token for the HTTP API (`/api/…`). Empty disables the API (503). |

The database rule matters in split deployments. A host with `APP_ENV=prod`
and a Mac with `APP_ENV=dev` would use **different** databases unless you pin
them, e.g. `AUTOAPPLY_MONGO_DB=autoapply_dev` on the host.

## `profile.yaml`

See `profile.example.yaml` for a complete annotated file.

### Top level

| Key | Meaning |
|---|---|
| `resume_pdf` | Path to your text-based resume PDF (`~` is expanded). Imported on every seed. |
| `company_blacklist` | Companies never to apply to. Whole-word, case-insensitive match against the company name. |

### `profile`

| Key | Required | Notes |
|---|---|---|
| `first_name`, `last_name`, `email` | ✅ | |
| `phone` | ✅ | **National** number, without the country code (forms have a separate country selector). |
| `phone_country_code` | | e.g. `"+65"`. Used to pick the form's country option. |
| `city`, `state`, `country` | ✅ (`state` may be `""`) | Answer "City" / "Country" form fields (exact label match only). |
| `zip_code` | | Answers "Postal Code". Leave empty to be asked. |
| `address_line1`, `address_line2` | | Workday forms. |
| `bio` | ✅ | Short factual summary used as context for the cover letter. Keep it to facts in your resume. |
| `linkedin_url`, `portfolio_url` | | Filled into ATS forms that ask. |

### `search`

| Key | Default | Notes |
|---|---|---|
| `job_titles` | — | Every title is searched in every location, newest first. |
| `locations` | — | `Remote` means LinkedIn's remote filter on your first real location. |
| `remote_only` | `false` | Remote filter on every search. |
| `posted_within` | `any` | LinkedIn's "Date posted" filter: `day` (last 24 hours), `week`, `month`, or `any`. Also `/autoapply set posted …`. |
| `easy_apply_only` | `true` | LinkedIn's "Easy Apply" filter: only postings the bot can submit. Off, about 60% of results hand off to company sites and can only land on `/autoapply manual`, each costing a job-page visit. Also `/autoapply set easy_apply_only on|off`. |
| `salary_min` | `null` | Scored when the listing shows a salary. |
| `keywords_include` / `keywords_exclude` | `[]` | Whole-word match on title and description: include adds score, exclude disqualifies. |

### `bot`

| Key | Default | Notes |
|---|---|---|
| `enabled_platforms` | `[linkedin]` | Platforms to **search**. `indeed` is supported but **on hold** (Indeed currently refuses the bot's browser; see the README's Platforms table). When enabled, Indeed runs in a visible Chrome window on the Mac. |
| `auto_apply_platforms` | `[linkedin, indeed]` | Appliers allowed to **submit**. Hand-offs to other ATSs are recorded for manual applying. |
| `apply_mode` | `review` | `review`: every job reviewed. `watch`: the same, with a **visible** window for everything. `full_auto`: no review (not recommended). |
| `headless` | `true` | `true`: LinkedIn runs headless, and only Indeed's part of a run opens a Chrome window. `false`: a window for everything. Ignored in `watch` mode (always visible). |
| `min_match_score` | `75` | Jobs below this are filtered out. |
| `max_applications_per_day` | `5` | Counts `applied` + `unconfirmed` since local midnight, from the database, re-read before every application. If the database can't be asked, the limit counts as reached. Read live by the loop. |
| `delay_between_applications_seconds` | `45` | Gap between consecutive submissions. |
| `search_interval_seconds` | `1800` | Time between search cycles. Approvals are applied in between. |
| `max_pending_reviews` | `10` | New reviews pause while this many wait. |
| `max_reviews_per_run` | `null` | Usually set per run with `/autoapply start N`. |
| `timezone` | `Asia/Singapore` | The "day" for the daily limit, and the schedule's clock. |
| `schedule` | off | `enabled`, `days_of_week`, `start_time`, `end_time` (HH:MM). Outside the window: no searching, no applying. A window where start > end runs overnight. |
| `cover_letter_enabled` | `true` | |

### `llm`

| Key | Notes |
|---|---|
| `provider` | `groq` (default), `anthropic`, `openai`, `google`, `deepseek`. |
| `model` | Empty = the provider default in `autoapply/ai_engine.py`. |
| `api_key` | Optional; defaults to `AUTOAPPLY_GROQ_API_KEY`. Stored encrypted. |

## Screening answers

Answers live in the `screening_answers` collection, keyed by the normalized
question ("how many years of work experience do you have with python
(programming language)"). Short keyword keys (e.g. `sponsorship`) match any
question containing them; the longest keyword wins, and an exact question
match beats both. They're given in Telegram (see [telegram.md](telegram.md)),
listed with `/autoapply answers`, and **never** overwritten by a re-seed.

## Local data (`.autoapply_local/`, git-ignored)

| Path | Contents |
|---|---|
| `profile/browser_profile/` | The Chrome profile, **including your LinkedIn and Indeed sessions**, used by both headless and windowed runs. Never copy it to another machine. |
| `profile/experiences/resume.txt`, `profile/base_resume.pdf` | Imported by the seed. |
| `profile/resumes/`, `profile/cover_letters/`, `profile/job_descriptions/` | Per-job generated files (also stored in Mongo for resumes). |
| `dryrun/` | Dry-run screenshots. |
| `runner.log` | The runner's log (launchd's own output: `~/Library/Logs/autoapply-runner.log`). |
