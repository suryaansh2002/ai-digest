# Roadmap: POC → Product

This document lays out how the AI News Digest evolves from a single-user personal
project into a multi-tenant product. It captures the strategy, a phased plan, the
decisions that are expensive to reverse, channel strategy, and unit economics.

> **Status today:** working POC. Shared interests, one digest for everyone,
> Telegram + HTTP API, $0 hosting. The pipeline, scoring, dedup, multi-channel-ready
> `send`/`broadcast`, cost logging, and config split are all product-grade bones —
> the work below is mostly *evolution*, not a rewrite.

---

## 1. The core reframe

A personal tool and a product differ on almost every axis:

| Dimension | Today (POC) | Product |
|---|---|---|
| Digest | One shared digest | N personalized digests |
| Interests / sources | Global `INTERESTS` constant + `sources.yaml` | Per-user preferences in the DB |
| Identity | Telegram chat IDs | Real accounts + auth + billing |
| Personalization | One shared digest | **2 preset editions** (Tech / Business); custom interests later as premium |
| Scheduling | In-process APScheduler, single node | Distributed jobs across workers |
| Channel | Telegram-first | Email-first + web hub + Telegram |
| Content stance | "my content to read" | Commercial redistribution of others' content |

---

## 2. Decisions to make first (hard to reverse)

These three shape the architecture and economics. Decide them before building around them.

### 2.1 Personalization model — **the** decision

**Decision: ship 2 preset editions, not custom interests.** Instead of letting each user define
their own interests (which forces per-user scoring and swings cost ~10×), generate a small fixed
number of shared editions and let users subscribe to one or both. This keeps scoring **shared**
(cost flat regardless of user count), removes all per-user ML complexity, and gives two crisp,
marketable personas.

**The two editions:**

| Lever | **Edition A — Core AI / Deep Tech** | **Edition B — AI for Professionals** |
|---|---|---|
| Reader | Researchers, engineers | PMs, founders, sales, marketing, ops — non-technical but want to stay current |
| Goal | Keep up with the research/eng frontier | Stay conversant, avoid FOMO, boost productivity with AI |
| Upweight | Research, model releases, training methods, interpretability, agents/RAG, safety, OSS w/ code | Product launches & what changed, practical AI-at-work, adoption case studies, funding/industry moves, policy, jargon-free explainers |
| Downweight | Hype, funding, listicles, productivity fluff | Dense papers, math, low-level engineering internals |
| Brief style | Technical substance (techniques, numbers, results) | Plain English: what it is + why it matters for your work + a talking point / how to use it |
| Sources | arXiv-heavy, lab blogs, technical curators, r/LocalLLaMA, HN | Product/industry news, company announcements (not the paper), business-AI newsletters, applied content |

Key insight: the editions nearly **invert** each other — Edition B *reclaims* the productivity /
"how to use AI" / funding content that Edition A penalizes. So they differ on three levers:
**rubric, summarize prompt, and (partly) source set**. Edition A ≈ today's digest.

**Cost:** 2 editions = 2 ranks + 2 summarizes/day ≈ **$0.50/month total, flat regardless of users.**
Marginal cost per user ≈ delivery only. No embeddings, no per-user LLM, none of the per-user
scoring architecture.

**Progression:** editions now → **custom interests later as a premium tier** (the per-user
scoring — naive / hybrid embed+rerank — becomes the paid upsell once demand justifies the cost
and complexity). 2 fixed editions is less granular, but that gap *is* the upsell, not a launch
blocker.

### 2.2 Content & legal posture — the sleeper risk
Scraping (Anthropic, Meta), reading full article bodies, and redistributing summaries is low-risk
for personal use and materially riskier as a paid product (copyright, site ToS, robots.txt).
Set an early stance: **link-first + short transformative summaries**, respect robots.txt/ToS,
drop sources that prohibit it, prefer official APIs / licensed feeds. Cheap to do now, painful to
retrofit, potentially existential if ignored.

### 2.3 Cost ceiling at scale
Groq's free tier dies on day one of real traffic. Plan for paid rates, batching, embedding-based
pre-filtering, cross-user caching of scored/summarized items, and **hard per-tenant cost budgets**
(extend the existing `llm_usage` logging into per-user budgets + alerts).

---

## 3. Phased plan

### Phase 1 — Editions + multi-channel (cheap launch)
- [ ] **Two editions** (Tech / Business): refactor the pipeline to an editions loop — gather once
      (shared), then rank + summarize per edition, each with its own `INTERESTS` rubric, summarize
      prompt, and source weights/subset. `digests` keyed by **(date, edition)**.
- [ ] **Edition subscription**: add an `editions` field to `users` (`["tech"]` / `["business"]` /
      both); `broadcast` sends each user their edition(s); `/today` takes an edition.
- [ ] **Email delivery** alongside Telegram (templated HTML). Generalize `broadcast` to deliver per
      user on their chosen channel + edition.
- [ ] **Lightweight signup**: landing page + email capture (email = identity for now, same pattern
      as Telegram chat IDs) — no full accounts/auth yet.

> Deferred until demand is proven: full accounts & auth, a web app, and a distributed job queue.
> Editions keep scoring shared, so the in-process scheduler is fine for launch — revisit when the
> premium per-user tier (custom interests) or scale forces it.

### Phase 2 — Accounts, retention & the premium tier
- [ ] **Accounts & auth** (email magic-link / OAuth) — graduate from email/chat-id identity once
      signups justify it.
- [ ] **Custom interests (premium)**: the per-user personalization deferred from v1 — start with
      the hybrid approach (embeddings pre-filter the corpus → small per-user LLM re-rank). This is
      the paid upsell above the free editions.
- [ ] **Feedback loop**: 👍/👎 per item → tune the edition rubrics, and (for premium) learn each
      user's profile over time.
- [ ] **Source catalog + health monitoring**: a curated catalog mapped to editions; auto-detect
      dead feeds (already a real failure mode).

### Phase 3 — Monetization & scale
- [ ] **Billing** (Stripe) + tiers (free: pick an edition; paid: custom interests, more sources,
      multiple digests/day, more channels).
- [ ] **Job queue + workers** (Arq / Celery / Temporal) — replace the in-process scheduler once
      the premium per-user tier or user volume outgrows a single node.
- [ ] **Web app**: onboarding, preference management, digest archive (the HTTP API is the skeleton).
- [ ] **Observability**: error tracking (Sentry), metrics/dashboards, per-tenant cost tracking.
- [ ] **Reliability**: retries, dead-letter handling, delivery-time SLOs, provider failover
      (generalize the existing model fallback).
- [ ] **Compliance**: GDPR (export/delete), privacy policy, ToS, CAN-SPAM unsubscribe.

---

## 4. Cross-cutting gaps (needed regardless of phase)

- [ ] **Tests + CI** — none today; can't safely ship pipeline/scoring changes without them.
- [ ] **Secrets management** — move off `.env`/dashboard to a real secrets store with rotation.
- [ ] **Rate limiting & abuse controls** — `/ask`, `/summariseurl` are unauthenticated LLM spend;
      add per-user quotas, input validation, and an **SSRF guard** on user-supplied URLs.
- [ ] **Admin tooling** — user management, source curation, manual re-runs.

---

## 5. Channel strategy

Target audience: **individual professionals + dev/enthusiast community, still validating** (not B2B
for now). That points to a lean, consumer-style, dual-channel approach.

| Channel | Role | Why |
|---|---|---|
| **Telegram** | Keep — community & power-user home | Already built, free; interactive `/ask`, `/summarisemath` are a genuine edge |
| **Email** | Add next — primary digest + validation lever | Where the "morning digest" habit lives; trivial onboarding; broadest reach; monetizable |
| **Web app** | Later — the hub | Accounts, prefs, archive, interactive UI; needed for billing |
| **Slack / B2B** | Skip for now | Different, heavier motion; revisit only if companies ask |

**Validation-first principle:** don't build accounts/billing/web before demand is proven.
- Stand up a **one-page landing site + email capture** (email = identity for now, same pattern as
  Telegram chat IDs) — the highest-signal, lowest-cost demand test.
- Keep Telegram as-is for early adopters.
- **Instrument both** (`/start`s vs email signups) so real data answers "who's the customer."

---

## 6. Unit economics (cost to serve one customer)

Based on the POC's measured costs (`rank` ~13k tokens ≈ $0.0072, `summarize` ~1.5k ≈ $0.001 per
run) at paid Groq rates. Free tier = $0 today; these are the "what it would cost" figures.

### v1 — editions (shared scoring): marginal cost per user ≈ $0
Each edition = 2 LLM calls/day (rank + summarize). Gather is shared across editions.

| Editions | LLM cost / month (total, **flat regardless of user count**) |
|---|---|
| 1 (today) | ~$0.25 |
| 2 (Tech + Business) | ~$0.50 |

Because scoring is shared, **adding a user costs only delivery** (a fraction of a cent of email).
This is the whole point of editions: serve thousands of users for the price of two digests.

### Premium — custom interests (per-user scoring), later tier
Only the paying users who opt into custom interests incur per-user scoring cost:

| Approach | Per premium user / month |
|---|---|
| Naive (full LLM rank per user) | ~$0.25 |
| Hybrid re-rank (embeddings + small per-user LLM pass) | ~$0.10–0.15 |
| Pure embeddings (no per-user LLM) | ~$0.01–0.05 |

### Non-LLM, amortized
- **Email**: ~$0–1 per 1,000 sends → ~$0.01–0.03/user/month (free tiers cover thousands).
- **DB + compute**: one small worker + Atlas serves hundreds–thousands of users → a few cents/user.

### Headline
- **Free / editions tier: a few cents per user per month, all-in** — dominated by amortized infra,
  not LLM. ~$0.50/month LLM total + ~$50–80/month infra at 1,000 users.
- **Premium / custom interests: ~5–25¢ per user**, only for those who opt in.

### The wildcard: on-demand features
The digest is cheap and predictable. **Interactive commands (`/ask`, `/summarisemath`) run the
bigger reasoning model per call** and are the real variable cost — a power user can dwarf many
digest users. In a product:
- meter per user (extend `llm_usage` → per-user budgets),
- gate behind a paid tier or daily quota,
- price the tier to cover heavy use.

---

## 7. Suggested next three moves

1. **Build the 2-edition pipeline** — refactor to an editions loop, draft the Edition B (Business)
   rubric + plain-English summarize prompt, add `editions` to `users`/`digests`. Cheap, shared
   scoring, immediate product story.
2. **Add email delivery** — proves the channel most individuals want; forces output to be
   templatized and channel-agnostic (per edition).
3. **Decide & document the content/legal posture** — cheap now, painful later.

---

*Last updated: 2026-05-31. This is a living document — revise as validation data comes in.*
