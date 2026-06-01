# CLAUDE.md — notes for future Claude sessions

Operational guidance for working on this repo. Read alongside [README.md](README.md)
(user-facing docs) and [ROADMAP.md](ROADMAP.md) (product direction). This file is the
"what you'll wish you'd known" — conventions, gotchas, and the safe way to test.

## What this is
A self-hosted FastAPI service (the "AI News Digest"): fetch AI/ML news → score with Groq →
rank/dedupe → store in MongoDB → deliver to Telegram. Plus an HTTP API and an interactive
Telegram bot. Single shared "deep-tech" digest today; a second "AI for professionals" edition
is planned (see ROADMAP).

## ⚠️ Critical: the MongoDB is SHARED with production
`.env`'s `MONGO_URL` points at the **same Atlas cluster the deployed Render service uses.**
Local runs read and write the **live** database. Therefore:
- **Never** drop collections, reset `sent` flags, or mutate docs casually — it affects prod.
  (This bit us: a debugging `update_many({}, {sent:false})` made prod re-surface old items.
  Recovery: re-mark articles referenced in past `digests` as `sent:true`.)
- **Never** call `run_pipeline()` or `broadcast_long()` to "test" — they broadcast to ALL
  subscribers. Only do a real broadcast when the user explicitly asks.

## How to test safely (admin-only preview)
To preview a digest WITHOUT spamming subscribers or touching the DB: replicate the pipeline
selection in a script and send only to the admin chat, read-only. Pattern:
```python
from app import telegram
from app.config import settings
# ... gather → dedupe → recency → rank → penalties → rank_score → dedupe_clusters
#     → two-tier select (_cap_fill) → summarize ...
md = "<b>🧪 TEST (admin only)</b>\n\n" + render_md(top)
await telegram.send_long(md, chat_id=settings.telegram_chat_id)   # admin ONLY, no broadcast
# do NOT write to `digests`, do NOT bulk_write sent=True
```
`settings.telegram_chat_id` (8627097278) is the admin. This is how every test this session was
done. The user reviews it in Telegram, then approves a real run.

## Running locally
- Always use the venv: `.venv/bin/python`, `.venv/bin/uvicorn` (not system python).
- Start server: `.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000` (background it).
- Health: `curl -s localhost:8000/health`. Manual real run: `POST /run` with `x-api-key`.
- **Restart the server after editing `config.yaml`** — config loads at startup.
- Compile check after edits: `.venv/bin/python -c "from app.main import app; print('ok')"`.

## Config model
- **Secrets → `.env`** (gitignored): `GROQ_API_KEY`, `MONGO_URL`, `TELEGRAM_*`, `API_KEY`.
- **Tuning → `config.yaml`** (committed): models, cron, thresholds, scoring weights, recency
  overrides, source penalties. **`config.yaml` overrides env** (passed as init kwargs in
  `app/config.py`). Add new tuning as a `Settings` field + a `config.yaml` entry.
- Models: default `llama-3.3-70b-versatile`; reasoning `openai/gpt-oss-120b` (used only by
  `/ask` and `/summarisemath`, auto-falls back to default on error).

## Pipeline shape (app/pipeline.py)
`gather_all → dedupe_against_db → insert new → recency filter → rank (batched) →
source penalty/weight/recency → dedupe clusters → two-tier select + diversity cap →
summarize → store digest → broadcast`. Key functions: `run_pipeline`, `rank`, `summarize`,
`render_md`, `_rank_score`, `_dedupe_clusters`, `_cap_fill`, the source helpers.

## Non-obvious decisions (don't "fix" these without understanding)
- **Dedup is sent-based, not storage-based.** `dedupe_against_db` skips only `sent:true` items.
  Inserted-but-unsent items stay eligible — otherwise good items that missed a cut vanish forever.
- **Recency is per-source.** `_lookback_hours_for` gives slow quality sources (labs, safety,
  weekly curators) a 7-day window; the firehose stays 72h. Date-less scraped items use
  `fetched_at` (first-seen) as the recency anchor.
- **Scoring is batched at temp 0** (`RANK_BATCH=40`). One giant rank call made the model
  saturate at 100; batching restores discrimination. Dedup is a separate focused pass over the
  top `DEDUP_CANDIDATES`.
- **Two-tier selection.** Strong items (`>= strong_score*10`) always included; weak items
  (`min_score*10 .. strong`) only pad when `< min_strong` strong ones exist. The diversity cap
  (`_cap_fill`) relaxes for strong items but stays hard for weak padding.
- **Cron fires in UTC; digests are dated in `timezone`** (Asia/Singapore) via `local_today()`/
  `local_now()`. So the 7am-SGT digest is dated correctly and `/today` matches.
- **Telegram uses `parse_mode=HTML`** (Markdown was too fragile). Escape only `& < >`
  (`_html_escape`). Long messages split with `(1/N)` part markers; 4096-char hard cap.
- **All Groq calls go through `_chat`** — it logs usage to `llm_usage`, strips `<think>` blocks
  from reasoning models, and falls back to the default model if a reasoning model errors. Use it,
  don't call the SDK directly.
- **`title_suffix` param** on `render_md`/`run_pipeline` is for one-off labels (e.g. "- Improved");
  defaults to "" so scheduled runs stay normal.

## Source reading quirks (on-demand commands)
- arXiv `abs` → fetched as `/html/` full text (for `/summarisemath` equations).
- Reddit posts read via per-post `.rss` (datacenter IPs are 403'd on HTML/.json); self-text or
  the linked external article. Crossposts/discussion-only threads can't be read.
- Medium / X hard-block scraping → return a clear "can't read" message.

## Deployment
Render (Docker, free) runs from GitHub; **changes go live only on redeploy.** The user manages
deploys — don't assume prod has local changes. Telegram webhook persists across deploys. Tuning
is committed in `config.yaml` (no env vars needed for it); only the `sync:false` secrets are set
in the Render dashboard.

## Known gaps / TODO
- **No tests, no CI** — verify changes with the admin-only preview + compile check.
- Scrape-only sources still wanted: Mistral, Transformer Circuits, vLLM (no clean feed; need the
  Anthropic/Meta-style scraper).
- Second "AI for professionals" edition not built yet (ROADMAP phase 1).

## Working style the user expects
- Be honest and measure before claiming — when a digest looks wrong, run a diagnostic and show
  the data rather than guessing.
- Test to the admin chat, get approval, then do real broadcasts.
- Flag side effects (especially anything touching the shared DB).
