"""AI-for-Professionals edition — a SEPARATE pipeline from app/pipeline.py.

Same machinery (batched scoring, two-tier select, dedup, diversity cap) but its
own sources, rubric, prompts, weights, and Mongo collections. Reuses the generic,
edition-agnostic helpers from app.pipeline (Groq wrapper, dedup/cap math, dup
detection, html/freshness) and the fetchers from app.sources.

For now it DELIVERS TO ADMINS ONLY (trial phase) — see `_send_admins`.
"""
import asyncio
import json
import logging
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml
from pymongo import UpdateOne

from app import telegram
from app.config import local_now, local_today, settings
from app.db import articles_business, digests_business, users
from app.pipeline import (
    DEDUP_CANDIDATES,
    MIN_SCORE_COVERAGE,
    RANK_BATCH,
    PipelineAbort,
    _acquire_run_lock,
    _alert_admin,
    _chat,
    _check_source_health,
    _detect_duplicates,
    _fetch_with_timeout,
    _freshness,
    _html_escape,
    _reasoning_model,
    _release_run_lock,
    _source_group,
)
from app.sources import fetch_article_text, fetch_rss, fetch_scrape  # noqa: F401

log = logging.getLogger(__name__)

SOURCES_FILE = Path(__file__).resolve().parent.parent / "sources_business.yaml"

# --- The mandate: what this edition is FOR -----------------------------------
INTERESTS = """- Major AI product & model launches and what they let people DO (ChatGPT/Claude/Gemini/Copilot features, new capabilities, availability, pricing)
- Significant capability shifts — what's newly possible (agents, voice, video, coding/Office assistants)
- Enterprise & industry adoption: how real companies are deploying AI, with concrete outcomes
- Material business moves: notable funding, M&A, partnerships, and strategy from leading AI players (OpenAI, Anthropic, Google, Microsoft, Meta, Nvidia, etc.)
- AI policy, regulation, safety, and societal impact that affects business and work
- Credible, practical insight on USING AI well at work — workflows and what actually works, from authoritative sources
- Big-picture analysis that helps a professional understand and discuss where AI is heading

This reader is a smart non-technical professional (PM, founder, sales, marketing, ops, exec) who wants to stay informed, sound conversant, and use AI to be more productive."""

# --- Tuning (kept here for the trial; can graduate to config.yaml later) ------
MIN_SCORE = 7          # floor (0-10): below MIN_SCORE*10 never appears
STRONG_SCORE = 8       # >= STRONG_SCORE*10 always included
MIN_STRONG = 5         # if this many strong items exist, don't pad with weak
TOP_N = 10
MAX_PER_SOURCE_FETCH = 30
MAX_PER_SOURCE_DIGEST = 3
RECENCY_BOOST_MAX = 5.0
LOOKBACK_DEFAULT = 48  # hours — journalism is daily

# Wider window for sources that publish a few times a week, not daily: weekly-cadence
# analysts/newsletters AND the labs (their news pages are scraped, now date-gated, so a
# 7-day window surfaces a recent launch without re-flooding the back-catalogue).
LOOKBACK_OVERRIDES = [
    {"match": ["One Useful Thing", "Exponential View", "Stratechery", "Lenny", "MIT Tech",
               "Big Technology", "AI Snake Oil", "Interconnects", "ChinAI"], "hours": 168},
    {"match": ["Mistral", "OpenAI", "Anthropic", "Google Keyword", "DeepMind", "Meta AI"],
     "hours": 168},
]

# Ordering weight (added to relevance for sort only, like the tech edition).
SOURCE_WEIGHTS = [
    {"match": ["One Useful Thing", "Exponential View", "Stratechery", "Platformer",
               "MIT Tech", "Big Technology", "AI Snake Oil", "Interconnects", "ChinAI",
               "OpenAI", "Anthropic", "Mistral", "Google Keyword"], "weight": 12},
    {"match": ["TechCrunch", "The Verge", "Wired", "Ars Technica", "The Decoder",
               "The Guardian"], "weight": 6},
]

VALID_CATEGORIES = {"Launch", "Industry", "Adoption", "Policy", "Productivity", "Analysis"}

# Summarize selected items from the full article body (richer, real specifics) and
# fall back to the RSS excerpt on failure / thin pages.
SUMMARIZE_FROM_FULL_TEXT = True
BODY_FETCH_TIMEOUT = 15        # seconds, per item
BODY_MIN_CHARS = 400          # below this, treat as thin/paywalled -> use excerpt
BODY_MAX_CHARS = 1500        # chars of body fed into the summarize prompt per item
SUMMARIZE_BATCH = 2          # items per reasoning-model summarize call — small so
                             # gpt-oss-120b reliably finishes the JSON AND writes
                             # full-length briefs (large batches exhausted its budget)

# Soft per-category cap so the digest spreads across themes (0 disables). Soft =
# preferred in the first pass, relaxed before dropping otherwise-good items.
MAX_PER_CATEGORY_DIGEST = 3

# Post-summarize voice/grounding validation with one targeted regeneration.
VALIDATE_BRIEFS = True


# --- per-source helpers (business weights/windows) ---------------------------
def _bweight(source: str) -> float:
    s = (source or "").lower()
    for tier in SOURCE_WEIGHTS:
        for m in tier["match"]:
            if m.lower() in s:
                return float(tier["weight"])
    return 0.0


def _blookback(source: str) -> int:
    s = (source or "").lower()
    for tier in LOOKBACK_OVERRIDES:
        for m in tier["match"]:
            if m.lower() in s:
                return int(tier["hours"])
    return LOOKBACK_DEFAULT


def _brecency_boost(published, now: datetime) -> float:
    if not published:
        return 0.0
    pub = published if published.tzinfo else published.replace(tzinfo=timezone.utc)
    age_h = (now - pub).total_seconds() / 3600
    if age_h <= 0:
        return RECENCY_BOOST_MAX
    frac = max(0.0, 1.0 - age_h / max(1, LOOKBACK_DEFAULT))
    return RECENCY_BOOST_MAX * frac


def _brank_score(it: dict, now: datetime) -> float:
    return it.get("llm_score", 50) + _bweight(it.get("source", "")) + _brecency_boost(
        it.get("published"), now
    )


def _bdedupe_clusters(items, groups, now):
    drop: set[int] = set()
    for g in groups:
        members = [i for i in g if i not in drop]
        if len(members) < 2:
            continue
        rep = max(members, key=lambda i: items[i].get("rank_score", 0))
        best_q = max(items[i].get("llm_score", 0) for i in members)
        items[rep]["llm_score"] = max(items[rep].get("llm_score", 0), best_q)
        items[rep]["rank_score"] = _brank_score(items[rep], now)
        for i in members:
            if i != rep:
                drop.add(i)
    return [it for idx, it in enumerate(items) if idx not in drop], len(drop)


def _select(strong: list[dict], weak: list[dict]) -> list[dict]:
    """Two-tier selection (strong always; weak only pads when strong is scarce),
    with a HARD per-source cap and a SOFT per-category cap layered on top.

    Source cap: relaxed for strong (all strong content is worth showing) but hard
    for weak padding. Category cap: a soft preference — respected on the first
    pass, then relaxed before we'd drop an otherwise-good item.
    """
    chosen: list[dict] = []
    src_count: dict[str, int] = {}
    cat_count: dict[str, int] = {}

    def pick(pool, *, source_cap, cat_cap):
        leftover = []
        for it in pool:
            if len(chosen) >= TOP_N:
                leftover.append(it)
                continue
            g = _source_group(it.get("source", ""))
            c = it.get("category") or ""
            if source_cap and MAX_PER_SOURCE_DIGEST > 0 and src_count.get(g, 0) >= MAX_PER_SOURCE_DIGEST:
                leftover.append(it)
                continue
            if cat_cap and MAX_PER_CATEGORY_DIGEST > 0 and c and cat_count.get(c, 0) >= MAX_PER_CATEGORY_DIGEST:
                leftover.append(it)
                continue
            chosen.append(it)
            src_count[g] = src_count.get(g, 0) + 1
            if c:
                cat_count[c] = cat_count.get(c, 0) + 1
        return leftover

    # Strong core: respect both caps for diversity...
    leftover_strong = pick(strong, source_cap=True, cat_cap=True)
    # ...then relax both caps for remaining strong (don't discard strong content).
    if len(chosen) < TOP_N:
        pick(leftover_strong, source_cap=False, cat_cap=False)
    # Weak padding only when strong is scarce; source cap stays HARD, category soft.
    if len(chosen) < TOP_N and len(strong) < MIN_STRONG:
        leftover_weak = pick(weak, source_cap=True, cat_cap=True)
        if len(chosen) < TOP_N:
            pick(leftover_weak, source_cap=True, cat_cap=False)  # relax category only
    return chosen[:TOP_N]


# --- gather (reads sources_business.yaml) ------------------------------------
def _business_source_names(cfg: dict) -> list[str]:
    """Source names gather_all is expected to produce (for dead-feed detection)."""
    return [e["name"] for e in cfg.get("rss") or []] + \
           [e["name"] for e in cfg.get("scrape") or []]


async def gather_all() -> list[dict]:
    with open(SOURCES_FILE) as f:
        cfg = yaml.safe_load(f) or {}
    tasks = []
    for entry in cfg.get("rss") or []:
        tasks.append(_fetch_with_timeout(
            fetch_rss(entry["url"], entry["name"], MAX_PER_SOURCE_FETCH), entry["name"]))
    for entry in cfg.get("scrape") or []:
        tasks.append(_fetch_with_timeout(fetch_scrape(
            name=entry["name"], listing_url=entry["url"], link_pattern=entry["pattern"],
            base_url=entry["base"], limit=entry.get("limit", 10),
        ), entry["name"]))
    results = await asyncio.gather(*tasks, return_exceptions=True)
    seen: dict[str, dict] = {}
    for batch in results:
        if isinstance(batch, Exception):
            log.warning("business source fetch raised: %s", batch)
            continue
        for item in batch:
            seen.setdefault(item["_id"], item)
    return list(seen.values())


async def dedupe_against_db(items: list[dict]) -> list[dict]:
    if not items:
        return []
    ids = [it["_id"] for it in items]
    cursor = articles_business.find({"_id": {"$in": ids}, "sent": True}, {"_id": 1})
    sent = {d["_id"] async for d in cursor}
    return [it for it in items if it["_id"] not in sent]


# --- scoring (business rubric) -----------------------------------------------
_SCORE_RUBRIC = (
    "You are scoring AI news items for a digest read by a SMART, NON-TECHNICAL professional "
    "(PM, founder, sales, marketing, ops, exec) who wants to stay informed, sound conversant "
    "about AI, and use it well at work.\n\n"
    "Score each item 0-100 by ONE question: how much does this change what this reader should "
    "KNOW, THINK, or be able to DO? Judge consequence and importance — NOT mere topical "
    "relevance. Being about AI-at-work is not enough. Use the FULL range and spread scores; "
    "don't cluster at round numbers.\n\n"
    "REWARD genuinely consequential moves, even from less obvious sources: major product/model "
    "launches and what they newly enable, real capability shifts, material industry moves "
    "(funding/M&A/strategy that changes the competitive board), consequential policy or "
    "regulation, concrete enterprise adoption with real outcomes, and sharp analysis that "
    "reframes how a professional should think about AI.\n"
    "PENALIZE the merely-on-topic: incremental updates, rehashes of an already-saturated story, "
    "vague trend pieces, and 'AI is important' filler.\n"
    "HARD CAP at 30: 'N prompts/hacks/tips' listicles, generic hype, celebrity/pundit hot takes, "
    "SEO/marketing/get-rich content, basic explainers of long-known concepts, tool-comparison spam.\n"
    "This reader wants substance but is NOT a researcher: concrete capabilities, real outcomes, "
    "numbers, and plain-English 'how it works in practice' are welcome. DOWN-RATE (cap ~45) "
    "researcher/engineer-only material — dense research papers, heavy math, benchmark tables, "
    "low-level model internals — which belongs in a separate deep-technical digest.\n\n"
    "Calibration examples (generic; scores are guides, not exact targets):\n"
    "- A frontier lab ships a major new model or agent capability that changes what products can do -> ~90\n"
    "- A multi-billion-dollar funding round, acquisition, or strategic pivot by a leading AI player -> ~85\n"
    "- A solid enterprise case study with concrete adoption outcomes/numbers -> ~75\n"
    "- A thoughtful analysis piece that reframes an AI debate for decision-makers -> ~70\n"
    "- An incremental feature tweak, or a story already covered to death this week -> ~45\n"
    "- A dense research paper full of benchmark tables and heavy math -> ~40 (belongs in a technical digest)\n"
    "- A '10 ChatGPT prompts to 10x your productivity' listicle -> ~25\n\n"
)


async def _score_batch(batch: list[dict]) -> dict[int, dict]:
    """Score each item 0-100 AND assign a category in the same call. Returns
    {local_index: {"score": int, "category": str}}."""
    lines = []
    for i, it in enumerate(batch):
        title = (it.get("title") or "").replace("\n", " ").strip()
        excerpt = (it.get("summary") or "").replace("\n", " ").strip()
        line = f"[{i}] ({it['source']}) {title}"
        if excerpt:
            line += f"\n    {excerpt[:300]}"
        lines.append(line)
    prompt = (
        _SCORE_RUBRIC + f"INTERESTS:\n{INTERESTS}\n\nITEMS:\n" + "\n".join(lines) + "\n\n"
        "Also assign each item the single best CATEGORY from: Launch, Industry, Adoption, "
        "Policy, Productivity, Analysis.\n"
        'Respond as JSON: {"scores": [{"i": 0, "score": 73, "category": "Launch"}, ...]} '
        "with an entry for every item."
    )
    try:
        raw = await _chat(
            [{"role": "user", "content": prompt}],
            task="rank_business",
            response_format={"type": "json_object"},
            temperature=0.0,
        )
        data = json.loads(raw or "{}")
        out: dict[int, dict] = {}
        for s in data.get("scores", []):
            try:
                idx = int(s["i"])
                cat = (s.get("category") or "").strip().capitalize()
                out[idx] = {
                    "score": int(s["score"]),
                    "category": cat if cat in VALID_CATEGORIES else "",
                }
            except (KeyError, ValueError, TypeError):
                continue
        return out
    except Exception as e:
        log.warning("business _score_batch failed: %s", e)
        return {}


async def rank(items: list[dict]) -> list[list[int]]:
    if not items:
        return []
    batches = [items[s : s + RANK_BATCH] for s in range(0, len(items), RANK_BATCH)]
    results = await asyncio.gather(*[_score_batch(b) for b in batches])
    empty = [i for i, r in enumerate(results) if not r]
    if empty:
        log.warning("[business] rank: %d/%d batches empty; retrying once", len(empty), len(batches))
        retried = await asyncio.gather(*[_score_batch(batches[i]) for i in empty])
        for j, i in enumerate(empty):
            results[i] = retried[j]
    scored: dict[int, dict] = {}
    for bi, res in enumerate(results):
        for local, v in res.items():
            scored[bi * RANK_BATCH + local] = v
    # Abort on broad scoring failure (API outage) rather than ship a digest where
    # everything defaulted to 50; a genuinely quiet day still has high coverage.
    coverage = len(scored) / len(items)
    if coverage < MIN_SCORE_COVERAGE:
        raise PipelineAbort(
            f"business scoring failed: only {len(scored)}/{len(items)} scored "
            f"({coverage:.0%} < {MIN_SCORE_COVERAGE:.0%})"
        )
    for i, it in enumerate(items):
        v = scored.get(i)
        it["llm_score"] = max(0, min(100, v["score"])) if v else 50
        it["category"] = (v.get("category") if v else "") or ""
    top_idx = sorted(range(len(items)), key=lambda i: items[i]["llm_score"], reverse=True)
    return await _detect_duplicates(items, top_idx[:DEDUP_CANDIDATES])


# --- summarize (plain-English, business framing) -----------------------------
# "Advisor voice" — selected by the business-brief-voice design-panel workflow.
# Bans the templated "This X matters because…/You should…" skeleton and vacuous
# takeaways; mandates an item-specific, actionable takeaway and varied structure.
_SUMMARIZE_PROMPT = """You are writing an AI news digest for busy, smart professionals — product managers, founders, and operators who are sharp but are NOT AI researchers. You write like a trusted analyst briefing a colleague: plain-spoken, precise, never breathless. You explain the news and its significance; you do NOT give the reader instructions.

You will receive a list of news items. Each item is shown as "[i] (source) title" followed by an excerpt. Produce ONE brief per item.

OUTPUT FORMAT — for EACH item, output a block in EXACTLY this shape and nothing else (no preamble, no JSON, no markdown, no commentary):
@@@ i=<index> cat=<Category>
<the brief>

- One block per input item, "i" matching the item's index (starting at 0). Separate blocks with the @@@ line.
- <Category> must be EXACTLY one of: Launch, Industry, Adoption, Policy, Productivity, Analysis.
  - Launch: a new product, model, feature, or funding/financial event shipped or announced.
  - Industry: deals, partnerships, competitive moves, market structure, who's-fighting-whom.
  - Adoption: how organizations or people are (or aren't) actually using AI; readiness, uptake.
  - Policy: regulation, law, governance, safety rules, legal action.
  - Productivity: concrete tools/techniques that change how individuals get work done.
  - Analysis: trends, data, framing, "what this means" pieces with no single news event.
  Pick the single best fit. When torn, choose the category that best matches the item's primary thrust.

HOW TO WRITE THE "text" FIELD:
- Exactly 3-4 FULL sentences, 60-90 words. Never write just 1-2 short sentences — that is too thin and fails. But never exceed 90 words.
- Lead with what actually happened, keeping the REAL specifics: dollar figures, percentages, company and product names, dates. Do not round away the numbers.
- If a term would trip up a non-researcher (e.g. "agentic", "post-money valuation", "inference"), define it in a quick clause — don't lecture.
- End with a sharp, specific OBSERVATION about the story itself — a concrete consequence, a tension or contradiction in it, what to watch next, or a non-obvious implication. This is analysis, not advice. It must be specific to THIS story: if the closing line could be pasted onto another item, rewrite it.
- Do NOT address the reader or tell them what to do: no second person ("you", "your organization", "your team"), no "consider how...", no "this could help you...". The final line stands on its own as insight about the news.

HARD CONSTRAINTS (violating any of these is a failure):
- Do NOT use the skeleton "This [X] matters because..." or any close variant.
- Do NOT give advice or imperatives: no "You should...", "Consider how...", "Evaluate...", "Assess...", "Reflect on...", "Review your... strategy", "leverage this trend", "watch how this impacts your business".
- Do NOT write vacuous closers reusable on any story: "stay up to date", "explore how AI can help", "keep an eye on this space", "the implications for your organization".
- VARY sentence structure and rhythm across items. They must not all open the same way or follow the same shape. Mix short and long sentences. Some briefs can open with the number, some with the actor, some with the tension.
- No hype words: avoid "game-changer", "revolutionary", "groundbreaking", "unprecedented", "seismic", "disrupt".
- Sound like a person, not a form. If a draft reads like a fill-in-the-blank template, rewrite it.

Write each brief, then re-read it against the constraints before emitting the JSON."""


async def _fetch_bodies(items: list[dict]) -> dict[int, str]:
    """Fetch full article text for each item, concurrently and bounded. Returns
    {index: body} only for items whose body is usable (>= BODY_MIN_CHARS)."""
    if not SUMMARIZE_FROM_FULL_TEXT:
        return {}

    async def one(idx: int, url: str) -> tuple[int, str]:
        if not url:
            return idx, ""
        try:
            body = await asyncio.wait_for(fetch_article_text(url), timeout=BODY_FETCH_TIMEOUT)
        except Exception:
            body = ""
        return idx, (body or "")

    results = await asyncio.gather(*[one(i, it.get("url", "")) for i, it in enumerate(items)])
    bodies: dict[int, str] = {}
    for idx, body in results:
        if len(body) >= BODY_MIN_CHARS:
            bodies[idx] = body
    return bodies


_BRIEF_BLOCK_RE = re.compile(
    r"@@@\s*i\s*=\s*(\d+)\s+cat\s*=\s*([A-Za-z]+)\s*\n(.*?)(?=\n@@@|\Z)", re.S | re.I)


def _parse_briefs(raw: str) -> dict[int, dict]:
    """Parse the free-text @@@ block format into {index: {text, category}}.
    Used instead of JSON mode because the reasoning model can't satisfy Groq's
    json_object constraint (its reasoning tokens break strict-JSON validation)."""
    out: dict[int, dict] = {}
    for m in _BRIEF_BLOCK_RE.finditer(raw or ""):
        idx = int(m.group(1))
        cat = m.group(2).strip().capitalize()
        out[idx] = {"text": m.group(3).strip(),
                    "category": cat if cat in VALID_CATEGORIES else ""}
    return out


async def _summarize_chunk(chunk: list[dict], model: str | None) -> dict[int, dict]:
    """Summarize a small chunk (local indices 0..) in FREE-TEXT @@@ mode.
    model=reasoning for richer briefs; model=None (default 70B) for the reliable
    fallback. Returns {local_i: {text, category}}."""
    lines = []
    for i, it in enumerate(chunk):
        title = (it.get("title") or "").strip()
        src = (it.get("_src_text") or "").replace("\n", " ").strip()
        lines.append(f"[{i}] ({it['source']}) {title}\n    excerpt: {src[:BODY_MAX_CHARS]}")
    prompt = _SUMMARIZE_PROMPT + "\n\nITEMS:\n" + "\n".join(lines)
    try:
        raw = await _chat(
            [{"role": "user", "content": prompt}],
            task="summarize_business",
            model=model,
            temperature=0.3,
        )
        return _parse_briefs(raw)
    except Exception as e:
        log.warning("business summarize chunk failed: %s", e)
        return {}


def _apply_briefs(chunk: list[dict], res: dict[int, dict]) -> None:
    for local, v in res.items():
        if 0 <= local < len(chunk):
            it = chunk[local]
            text = (v.get("text") or "").strip()
            if text:
                it["brief"] = text
            c = (v.get("category") or "").strip().capitalize()
            if c in VALID_CATEGORIES:   # summarize may refine; else keep scoring's category
                it["category"] = c


async def _summarize_pass(targets: list[dict], model: str | None) -> None:
    chunks = [targets[s : s + SUMMARIZE_BATCH] for s in range(0, len(targets), SUMMARIZE_BATCH)]
    results = await asyncio.gather(*[_summarize_chunk(c, model) for c in chunks])
    for chunk, res in zip(chunks, results):
        _apply_briefs(chunk, res)


async def summarize(items: list[dict]) -> list[dict]:
    if not items:
        return []
    bodies = await _fetch_bodies(items)
    for i, it in enumerate(items):
        # Prefer full article body; fall back to the RSS excerpt.
        it["_src_text"] = (bodies.get(i) or it.get("summary") or "").replace("\n", " ").strip()

    # Primary pass: reasoning model (richest briefs) in small free-text chunks.
    await _summarize_pass(items, _reasoning_model())
    # Fallback: the reasoning model sometimes returns nothing (its answer lands
    # inside stripped <think> tags). Re-summarize any empty briefs with the
    # default 70B model, which reliably returns parseable output.
    missing = [it for it in items if not (it.get("brief") or "").strip()]
    if missing:
        log.info("[business] %d empty briefs after reasoning pass; 70B fallback", len(missing))
        await _summarize_pass(missing, None)
    for it in items:
        it.setdefault("brief", "")
    return items


# --- brief validation (voice + grounding) with one regeneration --------------
_BANNED_PHRASES = [
    "matters because", "you should", "consider how", "stay up to date",
    "keep an eye", "explore how ai", "game-changer", "game changer",
    "revolutionary", "groundbreaking", "unprecedented", "seismic",
    "in today's fast-paced world",
]
_SECOND_PERSON = re.compile(r"\b(you|your|you're|yours|yourself)\b", re.I)
_IMPERATIVE_START = re.compile(
    r"^(evaluate|assess|consider|reflect|review|watch|explore|remember|think|"
    r"leverage|adopt|prepare)\b", re.I)
_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
_PROPER_RE = re.compile(r"\b[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){1,2}\b")


def _voice_violations(text: str) -> list[str]:
    issues = []
    low = text.lower()
    for b in _BANNED_PHRASES:
        if b in low:
            issues.append(f"phrase:{b}")
    if _SECOND_PERSON.search(text):
        issues.append("second-person")
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    if sents and _IMPERATIVE_START.match(sents[-1]):
        issues.append("imperative-closer")
    wc = len(text.split())
    if wc < 60 or wc > 90:
        issues.append(f"wordcount:{wc}")
    return issues


def _grounding_issues(text: str, src: str) -> list[str]:
    """Conservative: flag specific numbers / multi-word proper nouns in the brief
    that don't appear in the source text. Skips if source is too thin to verify."""
    if not src or len(src) < 200:
        return []
    issues = []
    src_nums = {n.replace(",", "").rstrip(".") for n in _NUM_RE.findall(src)}
    for n in _NUM_RE.findall(text):
        nn = n.replace(",", "").rstrip(".")
        if len(nn.replace(".", "")) < 2:   # ignore tiny numbers to avoid noise
            continue
        if nn not in src_nums:
            issues.append(f"number:{n}")
    src_low = src.lower()
    for phrase in _PROPER_RE.findall(text):
        words = [w for w in phrase.split() if len(w) >= 4]
        if words and not any(w.lower() in src_low for w in words):
            issues.append(f"name:{phrase}")
    return issues


async def _regenerate_one(it: dict, reasons: list[str]) -> tuple[str, str]:
    src = (it.get("_src_text") or "").strip()
    item_line = (f"[0] ({it['source']}) {it.get('title', '')}\n"
                 f"    excerpt: {src[:BODY_MAX_CHARS]}")
    prompt = (
        _SUMMARIZE_PROMPT + "\n\nITEMS:\n" + item_line
        + "\n\nThe previous draft failed these checks: " + "; ".join(reasons)
        + ". Rewrite the single brief to fix them while obeying every rule above."
    )
    try:
        raw = await _chat(
            [{"role": "user", "content": prompt}],
            task="summarize_business",
            model=_reasoning_model(),   # free-text; reasoning model can't do JSON mode on Groq
            temperature=0.3,
        )
        parsed = _parse_briefs(raw)
        s = parsed.get(0) or next(iter(parsed.values()), {})
        return s.get("text", "") or "", (s.get("category") or "").strip().capitalize()
    except Exception as e:
        log.warning("[business] brief regeneration failed: %s", e)
        return "", ""


async def _validate_and_fix(items: list[dict]) -> list[dict]:
    """Flag briefs that break voice/format or grounding; attempt ONE regeneration
    each; keep whichever has fewer issues. Never loops."""
    if not VALIDATE_BRIEFS:
        return items
    to_fix = []
    for it in items:
        brief = (it.get("brief") or "").strip()
        if not brief:
            continue
        issues = _voice_violations(brief) + _grounding_issues(brief, it.get("_src_text", ""))
        if issues:
            to_fix.append((it, issues))
    if not to_fix:
        return items

    async def fix(it: dict, issues: list[str]) -> bool:
        new_text, new_cat = await _regenerate_one(it, issues)
        if not new_text:
            return False
        new_issues = _voice_violations(new_text) + _grounding_issues(new_text, it.get("_src_text", ""))
        if len(new_issues) < len(issues):           # keep the better of the two
            it["brief"] = new_text
            if new_cat in VALID_CATEGORIES:
                it["category"] = new_cat
            return True
        return False

    results = await asyncio.gather(*[fix(it, iss) for it, iss in to_fix])
    log.info("[business] brief validation: %d flagged, %d improved",
             len(to_fix), sum(1 for r in results if r))
    return items


def render_md(items: list[dict], title_suffix: str = "") -> str:
    today = local_today().isoformat()
    if not items:
        return f"<b>AI for Professionals — {today}{title_suffix}</b>\n\n<i>Quiet day.</i>"
    out = [f"<b>AI for Professionals — {today}{title_suffix}</b>", ""]
    for idx, it in enumerate(items, 1):
        title = (it.get("title") or "").strip() or it["url"]
        meta = []
        if it.get("category"):
            meta.append(_html_escape(it["category"]))
        meta.append(_html_escape(it["source"]))
        meta.append(f"{it.get('score', '?')}/10")
        fresh = _freshness(it.get("published"))
        if fresh:
            meta.append(fresh)
        out.append(f"{idx}. <b>{_html_escape(title)}</b>")
        out.append(it["url"])
        out.append("<i>" + " · ".join(meta) + "</i>")
        brief = (it.get("brief") or "").strip()
        if brief:
            out.append(_html_escape(brief))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


# --- admin-only delivery (trial phase) ---------------------------------------
async def _send_admins(md: str) -> int:
    cursor = users.find({"admin": True, "active": True}, {"_id": 1})
    admin_ids = [d["_id"] async for d in cursor]
    if not admin_ids and settings.telegram_chat_id:
        try:
            admin_ids = [int(settings.telegram_chat_id)]
        except (TypeError, ValueError):
            admin_ids = []
    delivered = 0
    for cid in admin_ids:
        if await telegram.send_long(md, chat_id=cid):
            delivered += 1
    return delivered


async def _run_pipeline(title_suffix: str = "", preview: bool = False) -> dict:
    """Run the business edition. preview=True is the safe admin-only mode: NO DB
    writes (no insert/bulk_write/upsert), recency anchored in-memory, and the
    digest is sent ONLY to the admin chat with a TEST header. Wrapped by
    run_pipeline(), which adds the run lock + abort handling."""
    raw_items = await gather_all()
    log.info("[business] gathered %d items (preview=%s)", len(raw_items), preview)

    if not preview:
        with open(SOURCES_FILE) as f:
            _cfg = yaml.safe_load(f) or {}
        present = {it.get("source") for it in raw_items}
        alerts: list[str] = []
        if not raw_items:
            alerts.append("0 items gathered (all sources failed?)")
        dead = await _check_source_health("business", _business_source_names(_cfg), present)
        if dead:
            alerts.append("dead feeds: " + ", ".join(dead))
        if alerts:
            await _alert_admin("⚠️ <b>AI-for-Professionals digest</b>\n" + "\n".join(alerts))

    new_items = await dedupe_against_db(raw_items)
    if not new_items:
        return {"status": "no_new", "edition": "business", "preview": preview}

    now = datetime.now(timezone.utc)

    if not preview:
        # insert genuinely-new items (store before scoring; recency anchor = fetched_at)
        existing = {d["_id"] async for d in articles_business.find(
            {"_id": {"$in": [it["_id"] for it in new_items]}}, {"_id": 1})}
        docs = [
            {**{k: it.get(k) for k in ("url", "title", "summary", "published", "source")},
             "_id": it["_id"], "fetched_at": now, "score": None, "brief": None, "sent": False}
            for it in new_items if it["_id"] not in existing
        ]
        if docs:
            try:
                await articles_business.insert_many(docs, ordered=False)
            except Exception as e:
                log.warning("[business] insert_many partial failure: %s", e)
        fetched_map = {d["_id"]: d.get("fetched_at") async for d in articles_business.find(
            {"_id": {"$in": [it["_id"] for it in new_items]}}, {"fetched_at": 1})}
    else:
        fetched_map = {}  # no DB writes in preview; anchor recency in-memory

    def _recent(it):
        eff = it.get("published") or fetched_map.get(it["_id"]) or (now if preview else None)
        if eff is None:
            return False
        if eff.tzinfo is None:
            eff = eff.replace(tzinfo=timezone.utc)
        return eff >= now - timedelta(hours=_blookback(it.get("source", "")))

    recent = [it for it in new_items if _recent(it)]
    log.info("[business] %d in lookback window", len(recent))

    dup_groups = await rank(recent)
    for it in recent:
        it["rank_score"] = _brank_score(it, now)
    deduped, merged = _bdedupe_clusters(recent, dup_groups, now)

    floor, strong_bar = MIN_SCORE * 10, STRONG_SCORE * 10
    deduped.sort(key=lambda x: x.get("rank_score", 0), reverse=True)
    strong = [it for it in deduped if it.get("llm_score", 0) >= strong_bar]
    weak = [it for it in deduped if floor <= it.get("llm_score", 0) < strong_bar]
    top = _select(strong, weak)
    for it in top:
        it["score"] = round(it.get("llm_score", 50) / 10)
    by_cat = dict(Counter((it.get("category") or "?") for it in top))
    log.info("[business] strong=%d weak=%d kept=%d merged=%d cats=%s",
             len(strong), len(weak), len(top), merged, by_cat)

    today_iso = local_today().isoformat()
    stats = {"gathered": len(raw_items), "in_lookback": len(recent),
             "duplicates_merged": merged, "strong": len(strong), "weak": len(weak),
             "kept": len(top), "by_category": by_cat}

    if not top:
        empty_md = render_md([], title_suffix)
        if preview:
            await telegram.send_long("🧪 TEST (admin only)\n\n" + empty_md,
                                     chat_id=settings.telegram_chat_id)
            return {"status": "no_qualifying", "count": 0, "edition": "business",
                    "preview": True, "stats": stats}
        if not await digests_business.find_one({"_id": today_iso}):
            await digests_business.update_one(
                {"_id": today_iso},
                {"$set": {"date": today_iso, "article_ids": [], "markdown": empty_md,
                          "created_at": now, "stats": stats}}, upsert=True)
        return {"status": "no_qualifying", "count": 0, "edition": "business", "stats": stats}

    top = await summarize(top)
    top = await _validate_and_fix(top)
    if all(not (it.get("brief") or "").strip() for it in top):
        raise PipelineAbort("business summarize returned no briefs for any item")
    md = render_md(top, title_suffix)

    if preview:  # admin-only, no writes
        await telegram.send_long("🧪 TEST (admin only)\n\n" + md,
                                 chat_id=settings.telegram_chat_id)
        return {"status": "sent", "count": len(top), "preview": True,
                "delivered_to_admins": 0, "edition": "business", "stats": stats}

    # Deliver FIRST, then persist. If we marked sent before delivery and the send
    # failed, sent-based dedup would never resurface these items — they'd be lost.
    # The accepted tradeoff is a small re-send risk over a silent-loss risk.
    delivered = await _send_admins(md)   # ADMIN-ONLY for now
    if delivered == 0:
        log.error("[business] delivery reached 0 admins; NOT marking sent "
                  "(items stay eligible for the next run)")
        await _alert_admin("⚠️ AI-for-Professionals digest: delivery reached 0 admins; "
                           "items kept eligible.")
        return {"status": "delivery_failed", "count": len(top),
                "delivered_to_admins": 0, "edition": "business", "stats": stats}

    await articles_business.bulk_write([
        UpdateOne({"_id": it["_id"]}, {"$set": {
            "score": it.get("score"), "llm_score": it.get("llm_score"),
            "rank_score": round(it.get("rank_score", 0), 2),
            "brief": it.get("brief"), "category": it.get("category"), "sent": True}})
        for it in top
    ], ordered=False)
    await digests_business.update_one(
        {"_id": today_iso},
        {"$set": {"date": today_iso, "article_ids": [it["_id"] for it in top],
                  "markdown": md, "created_at": now, "stats": stats}}, upsert=True)

    return {"status": "sent", "count": len(top), "delivered_to_admins": delivered,
            "edition": "business", "stats": stats}


async def run_pipeline(title_suffix: str = "", preview: bool = False) -> dict:
    """Public entry point for the business edition. Adds a per-(edition, date) run
    lock (no double-broadcast) and turns a PipelineAbort into an admin alert +
    'aborted' status. Preview runs skip the lock (they never broadcast/write)."""
    if preview:
        try:
            return await _run_pipeline(title_suffix, preview=True)
        except PipelineAbort as e:
            log.error("[business] preview aborted: %s", e)
            await _alert_admin(f"⚠️ AI-for-Professionals PREVIEW aborted: {e}")
            return {"status": "aborted", "reason": str(e), "edition": "business", "preview": True}

    key = f"business:{local_today().isoformat()}"
    if not await _acquire_run_lock(key):
        log.warning("[business] lock held for %s; skipping to avoid double-broadcast", key)
        return {"status": "locked", "edition": "business", "key": key}
    try:
        return await _run_pipeline(title_suffix, preview=False)
    except PipelineAbort as e:
        log.error("[business] digest aborted: %s", e)
        await _alert_admin(f"⚠️ AI-for-Professionals digest ABORTED (not broadcast): {e}")
        return {"status": "aborted", "reason": str(e), "edition": "business"}
    finally:
        await _release_run_lock(key)
