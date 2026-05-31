import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml
from groq import AsyncGroq
from pymongo import UpdateOne

from app import telegram
from app.config import local_today, settings
from app.db import articles, digests, llm_usage
from app.sources import (
    fetch_article_text,
    fetch_arxiv,
    fetch_hn,
    fetch_medium_tag,
    fetch_reddit_post,
    fetch_rss,
    fetch_scrape,
    is_reddit_post,
)

log = logging.getLogger(__name__)

INTERESTS = """- LLM research: model releases, training methods, scaling laws, RLHF/DPO/GRPO, evaluation, mechanistic interpretability
- Applied AI engineering: agent frameworks, RAG, inference optimization, serving infrastructure, tooling
- AI safety and alignment research
- Notable open-source releases — especially those with code, benchmarks, or reproducible results
- Major lab moves from OpenAI, Anthropic, Google DeepMind, Meta, Mistral, xAI, DeepSeek

DOWNWEIGHT: VC/funding announcements, hype takes, celebrity AI opinions,
basic tutorials, listicles, low-substance blog posts, generic productivity AI content."""

SOURCES_FILE = Path(__file__).resolve().parent.parent / "sources.yaml"


def _load_sources() -> dict:
    with open(SOURCES_FILE, "r") as f:
        return yaml.safe_load(f) or {}


# --- Groq call wrapper: usage logging + cost estimate + reasoning model -------

# Estimated USD per 1M tokens (input, output). Update to match Groq's current
# published rates: https://groq.com/pricing. Free tier bills $0, so these are
# notional figures for tracking what the workload *would* cost.
GROQ_PRICING: dict[str, tuple[float, float]] = {
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "deepseek-r1-distill-llama-70b": (0.75, 0.99),
    "openai/gpt-oss-120b": (0.15, 0.60),
    "openai/gpt-oss-20b": (0.10, 0.40),
}
_DEFAULT_PRICE = (0.60, 0.80)
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def _reasoning_model() -> str:
    return settings.groq_model_reasoning or settings.groq_model


def _est_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    in_rate, out_rate = GROQ_PRICING.get(model, _DEFAULT_PRICE)
    return round((prompt_tokens / 1e6) * in_rate + (completion_tokens / 1e6) * out_rate, 6)


async def _record_usage(task: str, model: str, usage) -> None:
    if not usage:
        return
    pt = getattr(usage, "prompt_tokens", 0) or 0
    ct = getattr(usage, "completion_tokens", 0) or 0
    tt = getattr(usage, "total_tokens", 0) or (pt + ct)
    try:
        await llm_usage.insert_one(
            {
                "ts": datetime.now(timezone.utc),
                "task": task,
                "model": model,
                "prompt_tokens": pt,
                "completion_tokens": ct,
                "total_tokens": tt,
                "est_cost_usd": _est_cost(model, pt, ct),
            }
        )
    except Exception as e:
        log.warning("usage log failed for %s: %s", task, e)


async def _chat(
    messages: list[dict],
    *,
    task: str,
    model: str | None = None,
    response_format: dict | None = None,
    temperature: float = 0.3,
) -> str:
    """Single entry point for all Groq chat calls. Records token usage/cost,
    strips <think> blocks from reasoning models, and falls back to the default
    model if a non-default (e.g. reasoning) model errors."""
    primary = model or settings.groq_model
    client = AsyncGroq(api_key=settings.groq_api_key)
    kwargs: dict = {"model": primary, "messages": messages, "temperature": temperature}
    if response_format:
        kwargs["response_format"] = response_format

    try:
        resp = await client.chat.completions.create(**kwargs)
    except Exception as e:
        if primary != settings.groq_model:
            log.warning(
                "model %s failed for %s (%s); falling back to %s",
                primary, task, e, settings.groq_model,
            )
            primary = settings.groq_model
            kwargs["model"] = primary
            resp = await client.chat.completions.create(**kwargs)
        else:
            raise

    await _record_usage(task, primary, getattr(resp, "usage", None))
    content = resp.choices[0].message.content or ""
    return _THINK_RE.sub("", content).strip()


async def gather_all() -> list[dict]:
    cfg = _load_sources()
    limit = settings.max_per_source
    tasks: list[asyncio.Task] = []

    for entry in cfg.get("rss") or []:
        tasks.append(asyncio.create_task(fetch_rss(entry["url"], entry["name"], limit)))
    for entry in cfg.get("scrape") or []:
        tasks.append(
            asyncio.create_task(
                fetch_scrape(
                    name=entry["name"],
                    listing_url=entry["url"],
                    link_pattern=entry["pattern"],
                    base_url=entry["base"],
                    limit=entry.get("limit", 10),
                )
            )
        )
    for category in cfg.get("arxiv") or []:
        tasks.append(asyncio.create_task(fetch_arxiv(category, limit)))
    for tag in cfg.get("medium_tags") or []:
        tasks.append(asyncio.create_task(fetch_medium_tag(tag, limit)))
    if cfg.get("hn"):
        tasks.append(asyncio.create_task(fetch_hn(50)))

    results = await asyncio.gather(*tasks, return_exceptions=True)

    seen: dict[str, dict] = {}
    for batch in results:
        if isinstance(batch, Exception):
            log.warning("source fetch raised: %s", batch)
            continue
        for item in batch:
            if item["_id"] not in seen:
                seen[item["_id"]] = item
    return list(seen.values())


async def dedupe_against_db(items: list[dict]) -> list[dict]:
    """Drop items already DELIVERED in a digest (sent=True). Items that were
    stored but never sent — they missed the top_n cut, scored just under the bar,
    or a run was interrupted — stay eligible so nothing important is lost; the
    recency filter ages out stale unsent items."""
    if not items:
        return []
    ids = [it["_id"] for it in items]
    cursor = articles.find({"_id": {"$in": ids}, "sent": True}, {"_id": 1})
    sent = {doc["_id"] async for doc in cursor}
    return [it for it in items if it["_id"] not in sent]


def _source_weight(source: str) -> float:
    s = (source or "").lower()
    for tier in settings.source_weights:
        for m in tier.get("match", []):
            if m.lower() in s:
                return float(tier.get("weight", 0))
    return 0.0


def _source_penalty(source: str) -> float:
    s = (source or "").lower()
    for tier in settings.source_quality_penalties:
        for m in tier.get("match", []):
            if m.lower() in s:
                return float(tier.get("penalty", 0))
    return 0.0


def _recency_boost(published, now: datetime) -> float:
    if not published:
        return 0.0
    pub = published if published.tzinfo else published.replace(tzinfo=timezone.utc)
    age_hours = (now - pub).total_seconds() / 3600
    if age_hours <= 0:
        return float(settings.recency_boost_max)
    frac = max(0.0, 1.0 - age_hours / max(1, settings.lookback_hours))
    return float(settings.recency_boost_max) * frac


def _rank_score(it: dict, now: datetime) -> float:
    """Ordering score: LLM relevance (0-100) + source authority + recency."""
    return (
        it.get("llm_score", 50)
        + _source_weight(it.get("source", ""))
        + _recency_boost(it.get("published"), now)
    )


def _dedupe_clusters(
    items: list[dict], groups: list[list[int]], now: datetime
) -> tuple[list[dict], int]:
    """Collapse same-story groups to one representative (highest rank_score). The
    survivor inherits the best LLM score in its cluster so the quality threshold
    judges the story by its strongest report, not whichever source we kept."""
    drop: set[int] = set()
    for g in groups:
        members = [i for i in g if i not in drop]
        if len(members) < 2:
            continue
        rep = max(members, key=lambda i: items[i].get("rank_score", 0))
        best_quality = max(items[i].get("llm_score", 0) for i in members)
        items[rep]["llm_score"] = max(items[rep].get("llm_score", 0), best_quality)
        items[rep]["rank_score"] = _rank_score(items[rep], now)
        for i in members:
            if i != rep:
                drop.add(i)
    kept = [it for idx, it in enumerate(items) if idx not in drop]
    return kept, len(drop)


def _source_group(source: str) -> str:
    """Normalize a source for diversity capping: all arXiv categories collapse to
    'arXiv', all Medium tags to 'Medium'; everything else is its own group."""
    s = source or ""
    if s.startswith("arXiv"):
        return "arXiv"
    if s.startswith("Medium"):
        return "Medium"
    return s


def _apply_diversity_cap(items: list[dict], top_n: int, cap: int) -> list[dict]:
    """Pick up to top_n items (already sorted best-first), allowing at most `cap`
    per source group. Hard cap: if there isn't enough diversity to reach top_n,
    ship fewer items rather than over-represent a single source."""
    if cap <= 0:
        return items[:top_n]
    chosen: list[dict] = []
    counts: dict[str, int] = {}
    for it in items:
        g = _source_group(it.get("source", ""))
        if counts.get(g, 0) < cap:
            chosen.append(it)
            counts[g] = counts.get(g, 0) + 1
            if len(chosen) >= top_n:
                break
    return chosen


async def rank(items: list[dict]) -> list[list[int]]:
    """Set it['llm_score'] (0-100) on each item via one Groq call. Returns
    duplicate groups (lists of indices into `items`) for clustering."""
    if not items:
        return []

    listing_lines = []
    for i, it in enumerate(items):
        title = (it.get("title") or "").replace("\n", " ").strip()
        excerpt = (it.get("summary") or "").replace("\n", " ").strip()
        line = f"[{i}] ({it['source']}) {title}"
        if excerpt:
            line += f"\n    {excerpt[:300]}"
        listing_lines.append(line)
    listing = "\n".join(listing_lines)

    prompt = (
        "You are scoring AI/ML news items for inclusion in a personal daily digest.\n"
        "Score each item from 0 to 100 for relevance against the interests below — use the "
        "FULL range so items can be ranked finely (avoid clustering everything at round "
        "numbers). Judge on substance, not how verbose the title is — a major model release "
        "or lab announcement with a terse title still rates highly if it matters. Be strict; "
        "reserve 85-100 for unusually substantive items (real research, model/tool releases "
        "with results, notable lab moves).\n"
        "HARD CAP at 30 (regardless of source or how polished the writing is) for low-substance "
        "content: listicles and 'N ways to / N tips / N prompts' posts, how-to tutorials and "
        "beginner guides, prompt-engineering tips, opinion/hype/'the first AI that...' "
        "clickbait, productivity or marketing content, and personal blog musings without new "
        "technical results. A slick Medium title does not earn a high score.\n"
        "Also identify groups of items that cover the SAME underlying story, release, paper, "
        "or announcement (the same news reported by different sources) so duplicates can be "
        "collapsed.\n\n"
        f"INTERESTS:\n{INTERESTS}\n\n"
        f"ITEMS:\n{listing}\n\n"
        "Respond as JSON: "
        '{"scores": [{"i": 0, "score": 73}, ...], "duplicate_groups": [[0, 5], [3, 7, 9]]}. '
        "Every item index must appear in scores. duplicate_groups lists only groups of 2+ "
        "items about the same story; use an empty list if there are none."
    )

    groups: list[list[int]] = []
    try:
        raw = await _chat(
            [{"role": "user", "content": prompt}],
            task="rank",
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        data = json.loads(raw or "{}")
        scores = {int(s["i"]): int(s["score"]) for s in data.get("scores", [])}
        for g in data.get("duplicate_groups", []) or []:
            idxs = []
            for x in g:
                try:
                    xi = int(x)
                except (TypeError, ValueError):
                    continue
                if 0 <= xi < len(items):
                    idxs.append(xi)
            if len(set(idxs)) >= 2:
                groups.append(sorted(set(idxs)))
    except Exception as e:
        log.warning("rank() failed, defaulting all scores to 50: %s", e)
        scores = {}

    if scores and len(scores) < len(items):
        log.warning("rank() returned %d/%d scores; missing default to 50", len(scores), len(items))

    for i, it in enumerate(items):
        it["llm_score"] = max(0, min(100, scores.get(i, 50)))

    return groups


async def summarize(items: list[dict]) -> list[dict]:
    if not items:
        return []

    listing_lines = []
    for i, it in enumerate(items):
        title = (it.get("title") or "").strip()
        excerpt = (it.get("summary") or "").strip()
        listing_lines.append(f"[{i}] ({it['source']}) {title}\n    excerpt: {excerpt[:400]}")
    listing = "\n".join(listing_lines)

    prompt = (
        "For each AI/ML news item below, write 2-3 sentences (<100 words total) covering "
        "(a) what the item concretely is or claims, and (b) why it matters to a "
        "researcher/engineer interested in:\n"
        f"{INTERESTS}\n\n"
        "Be specific — name techniques, numbers, models, or implications. "
        "Do not restate the title verbatim.\n\n"
        f"ITEMS:\n{listing}\n\n"
        'Respond as JSON: {"summaries": [{"i": 0, "text": "..."}, ...]} with an entry for every item.'
    )

    try:
        raw = await _chat(
            [{"role": "user", "content": prompt}],
            task="summarize",
            response_format={"type": "json_object"},
            temperature=0.3,
        )
        data = json.loads(raw or "{}")
        briefs = {int(s["i"]): s["text"] for s in data.get("summaries", [])}
    except Exception as e:
        log.warning("summarize() failed, leaving briefs empty: %s", e)
        briefs = {}

    for i, it in enumerate(items):
        it["brief"] = briefs.get(i, "")
    return items


def _html_escape(text: str) -> str:
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def render_md(items: list[dict]) -> str:
    today = local_today().isoformat()
    if not items:
        return f"<b>AI Digest — {today}</b>\n\n<i>Quiet morning.</i>"

    out = [f"<b>AI Digest — {today}</b>", ""]
    for idx, it in enumerate(items, 1):
        title = (it.get("title") or "").strip() or it["url"]
        score = it.get("score", "?")
        out.append(f"{idx}. <b>{_html_escape(title)}</b>")
        out.append(it["url"])
        out.append(f"<i>{_html_escape(it['source'])} · {score}/10</i>")
        brief = (it.get("brief") or "").strip()
        if brief:
            out.append(_html_escape(brief))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


async def run_pipeline() -> dict:
    raw_items = await gather_all()
    log.info("gathered %d items", len(raw_items))

    new_items = await dedupe_against_db(raw_items)
    log.info("%d new after dedupe", len(new_items))
    if not new_items:
        return {"status": "no_new"}

    now = datetime.now(timezone.utc)
    # new_items may include already-stored-but-unsent items; only insert the
    # genuinely new ones so we don't reset their fetched_at or error on dup _id.
    existing_cursor = articles.find(
        {"_id": {"$in": [it["_id"] for it in new_items]}}, {"_id": 1}
    )
    already_stored = {doc["_id"] async for doc in existing_cursor}
    docs = [
        {
            "_id": it["_id"],
            "url": it["url"],
            "title": it["title"],
            "summary": it["summary"],
            "published": it.get("published"),
            "source": it["source"],
            "fetched_at": now,
            "score": None,
            "brief": None,
            "sent": False,
        }
        for it in new_items
        if it["_id"] not in already_stored
    ]
    if docs:
        try:
            await articles.insert_many(docs, ordered=False)
        except Exception as e:
            log.warning("insert_many partial failure (likely dupes): %s", e)

    cutoff = now - timedelta(hours=settings.lookback_hours)

    # Date-less items (scraped lab pages expose no publish date) fall back to
    # fetched_at — when we FIRST saw them — as the recency anchor. Pull stored
    # fetched_at for every candidate so previously-seen items age out properly.
    fetched_map: dict[str, datetime] = {}
    async for doc in articles.find(
        {"_id": {"$in": [it["_id"] for it in new_items]}}, {"fetched_at": 1}
    ):
        fetched_map[doc["_id"]] = doc.get("fetched_at")

    def _recent(it: dict) -> bool:
        eff = it.get("published") or fetched_map.get(it["_id"])
        if eff is None:
            return False
        if eff.tzinfo is None:
            eff = eff.replace(tzinfo=timezone.utc)
        return eff >= cutoff

    recent = [it for it in new_items if _recent(it)]
    log.info("%d items in lookback window", len(recent))

    # 1) LLM relevance (0-100) + same-story duplicate groups.
    dup_groups = await rank(recent)
    # 1a) Discount sources the model systematically over-scores (e.g. Medium),
    #     applied before the quality bar so it affects qualifying, not just order.
    for it in recent:
        pen = _source_penalty(it.get("source", ""))
        if pen:
            it["llm_score"] = max(0, it.get("llm_score", 50) - pen)
    # 2) Ordering score = relevance + source authority + recency.
    for it in recent:
        it["rank_score"] = _rank_score(it, now)
    # 3) Collapse same-story duplicates to their best representative.
    deduped, merged = _dedupe_clusters(recent, dup_groups, now)
    # 4) Quality bar on the (cluster-best) LLM score; order by rank_score.
    threshold = settings.min_score * 10
    qualifying = [it for it in deduped if it.get("llm_score", 0) >= threshold]
    qualifying.sort(key=lambda x: x.get("rank_score", 0), reverse=True)
    top = _apply_diversity_cap(qualifying, settings.top_n, settings.max_per_source_digest)
    dropped_tail = max(0, len(qualifying) - len(top))
    # Display relevance as /10 from the 0-100 LLM score.
    for it in top:
        it["score"] = round(it.get("llm_score", 50) / 10)
    log.info(
        "scoring: recent=%d, dup_merged=%d, qualifying=%d (>=%d), kept=%d, dropped_tail=%d",
        len(recent), merged, len(qualifying), threshold, len(top), dropped_tail,
    )

    today_iso = local_today().isoformat()
    stats = {
        "gathered": len(raw_items),
        "new_after_dedupe": len(new_items),
        "in_lookback": len(recent),
        "duplicates_merged": merged,
        "qualifying": len(qualifying),
        "kept": len(top),
        "dropped_tail": dropped_tail,
        "min_score": settings.min_score,
        "top_n": settings.top_n,
    }

    # Nothing cleared the bar: don't spam users and don't clobber an existing
    # digest. Only record an empty "Quiet morning" digest if today has none yet.
    if not top:
        existing = await digests.find_one({"_id": today_iso})
        if not existing:
            await digests.update_one(
                {"_id": today_iso},
                {"$set": {
                    "date": today_iso,
                    "article_ids": [],
                    "markdown": render_md([]),
                    "created_at": now,
                    "stats": stats,
                }},
                upsert=True,
            )
        log.info("no qualifying items; skipped broadcast")
        return {"status": "no_qualifying", "count": 0, "stats": stats}

    top = await summarize(top)

    ops = [
        UpdateOne(
            {"_id": it["_id"]},
            {"$set": {
                "score": it.get("score"),
                "llm_score": it.get("llm_score"),
                "rank_score": round(it.get("rank_score", 0), 2),
                "brief": it.get("brief"),
                "sent": True,
            }},
        )
        for it in top
    ]
    await articles.bulk_write(ops, ordered=False)

    md = render_md(top)
    await digests.update_one(
        {"_id": today_iso},
        {
            "$set": {
                "date": today_iso,
                "article_ids": [it["_id"] for it in top],
                "markdown": md,
                "created_at": now,
                "stats": stats,
            }
        },
        upsert=True,
    )

    delivered = await telegram.broadcast_long(md)

    return {
        "status": "sent",
        "count": len(top),
        "delivered_to": delivered,
        "stats": stats,
    }


async def _latest_digest() -> dict | None:
    cursor = digests.find({}).sort("date", -1).limit(1)
    docs = [d async for d in cursor]
    return docs[0] if docs else None


def _looks_like_url(s: str) -> bool:
    return s.startswith("http://") or s.startswith("https://")


def _header(title: str, source: str, url: str) -> str:
    src = f"<i>{_html_escape(source)}</i>\n" if source else ""
    return f"<b>{_html_escape(title)}</b>\n{src}{_html_escape(url)}"


async def _resolve_target(arg: str | int) -> tuple[str, str, str] | str:
    """Resolve a digest item number or a URL to (title, source, url).
    Returns an error string (HTML) if it can't be resolved."""
    if isinstance(arg, str) and _looks_like_url(arg):
        return ("", "", arg.strip())

    try:
        n = int(arg)
    except (TypeError, ValueError):
        return "<i>Give an item number (e.g. 3) or a URL.</i>"

    digest = await _latest_digest()
    if not digest:
        return "<i>No digest available yet. Run /run first.</i>"
    ids = digest.get("article_ids") or []
    if not ids:
        return "<i>The latest digest has no items.</i>"
    if n < 1 or n > len(ids):
        return (
            f"<i>Item {n} is out of range — the latest digest "
            f"({digest['_id']}) has {len(ids)} items. Pick 1–{len(ids)}.</i>"
        )
    art = await articles.find_one({"_id": ids[n - 1]})
    if not art:
        return "<i>That article is no longer in the database.</i>"
    return (art.get("title") or art["url"], art.get("source", ""), art["url"])


_ARXIV_RE = re.compile(r"arxiv\.org/(?:abs|pdf|html)/([0-9]+\.[0-9]+(?:v[0-9]+)?)", re.I)


def _arxiv_html_url(url: str) -> str | None:
    """For an arXiv abs/pdf URL, return the full-text HTML URL, else None."""
    m = _ARXIV_RE.search(url)
    if not m:
        return None
    return f"https://arxiv.org/html/{m.group(1)}"


async def _read_body(url: str, fallback_art: dict | None = None) -> str | None:
    # Reddit blocks HTML/.json from datacenter IPs; read via the per-post .rss.
    # Self-text posts give a body; link posts point to a readable external URL.
    if is_reddit_post(url):
        text, external_url = await fetch_reddit_post(url)
        if text and len(text) >= 200:
            return text
        if external_url:
            log.info("following Reddit link post to %s", external_url)
            ext = await _read_body(external_url)
            if ext:
                return ext
        # Fall through to stored excerpt if available.
        if fallback_art:
            body = ((fallback_art.get("summary") or "") + "\n\n"
                    + (fallback_art.get("brief") or "")).strip()
            return body or None
        return None

    # For arXiv, prefer the full-text HTML page (has equations) over the abstract.
    html_url = _arxiv_html_url(url)
    if html_url and "/html/" not in url:
        html_body = await fetch_article_text(html_url)
        # Full papers are long; the abstract page is short. Require real length so a
        # "no HTML available" stub falls through to the abstract.
        if html_body and len(html_body) >= 2000:
            log.info("using arXiv HTML full text for %s", url)
            return html_body

    body = await fetch_article_text(url)
    if body and len(body) >= 200:
        return body
    if fallback_art:
        body = ((fallback_art.get("summary") or "") + "\n\n"
                + (fallback_art.get("brief") or "")).strip()
        return body or None
    return None


async def _groq_breakdown(
    title: str, source: str, url: str, prompt: str, *, task: str, model: str | None = None
) -> str:
    try:
        text = await _chat(
            [{"role": "user", "content": prompt}], task=task, model=model, temperature=0.3
        )
    except Exception as e:
        log.warning("Groq breakdown failed for %s: %s", url, e)
        return f"{_header(title or url, source, url)}\n\n<i>Failed — try again in a moment.</i>"
    return f"{_header(title or url, source, url)}\n\n{_html_escape(text)}"


_SUMMARY_PROMPT = (
    "You are briefing a technical reader (AI/ML researcher & engineer) on one article.\n"
    "Write a DETAILED breakdown of the content below. Use these plain-text sections, "
    "each on its own line, no markdown and no HTML tags:\n"
    "Overview: 1-2 sentences on what this is.\n"
    "Key points: 3-6 dash-prefixed lines with the concrete substance "
    "(techniques, numbers, results, claims).\n"
    "Why it matters: 1-2 sentences on the significance for LLM research, "
    "applied AI engineering, or AI safety.\n"
    "Caveats: optional 1-2 lines on limitations, hype, or missing detail.\n\n"
    "Be specific and faithful to the text. Do not invent facts not present.\n\n"
)

_MATH_PROMPT = (
    "You are a maths tutor explaining the mathematical content of the text below to a "
    "technical reader who wants the intuition AND the detail.\n"
    "FIRST decide whether the text contains substantive mathematics — equations, "
    "derivations, proofs, algorithms with formal complexity, loss functions, statistical "
    "methods, etc.\n"
    "If it does NOT, reply with exactly this single line and nothing else:\n"
    "No substantive maths to explain in this source.\n\n"
    "If it DOES, write a detailed but simple breakdown using these plain-text sections, "
    "each on its own line, no markdown and no HTML tags:\n"
    "The setup: what problem the maths is solving, in plain words.\n"
    "The key equations: for each important formula, state it in words (and simple inline "
    "notation like x^2, sum, integral), then explain every term.\n"
    "Step by step: walk through the derivation or algorithm in numbered dash lines, simply.\n"
    "Intuition: the 'why it works' in plain language.\n"
    "Be faithful to the source; do not invent maths that isn't there.\n\n"
)


async def summarise_digest_item(n: int = 1) -> str:
    """Read item N of the latest digest and return a detailed HTML breakdown."""
    target = await _resolve_target(n)
    if isinstance(target, str):
        return target
    title, source, url = target
    art = await articles.find_one({"url": url})
    body = await _read_body(url, fallback_art=art)
    if not body:
        return (f"{_header(title or url, source, url)}\n\n"
                "<i>Couldn't read the full article and no excerpt is available.</i>")
    prompt = f"{_SUMMARY_PROMPT}TITLE: {title}\nSOURCE: {source}\nARTICLE TEXT:\n{body}"
    return await _groq_breakdown(title, source, url, prompt, task="summarise")


_BLOCKED_HINT_DOMAINS = ("medium.com", "towardsdatascience.com", "x.com", "twitter.com")


def _unreadable_msg(url: str) -> str:
    note = (
        "the site blocks automated reading (Medium, X and some paywalled sites do)"
        if any(d in url for d in _BLOCKED_HINT_DOMAINS)
        else "the page couldn't be fetched (paywall, login, or non-article page)"
    )
    return (
        f"{_header(url, '', url)}\n\n"
        f"<i>Couldn't read that page — {note}. "
        "arXiv links and most blogs work well.</i>"
    )


async def summarise_url(url: str) -> str:
    """Deep-read an arbitrary URL and return a detailed HTML breakdown."""
    if not _looks_like_url(url):
        return "<i>That doesn't look like a URL. Usage: /summariseurl https://…</i>"
    body = await _read_body(url)
    if not body:
        return _unreadable_msg(url)
    prompt = f"{_SUMMARY_PROMPT}URL: {url}\nARTICLE TEXT:\n{body}"
    return await _groq_breakdown("", "", url, prompt, task="summariseurl")


async def summarise_math(arg: str | int) -> str:
    """Explain the mathematical content of a digest item (by N) or a URL."""
    target = await _resolve_target(arg)
    if isinstance(target, str):
        return target
    title, source, url = target
    art = await articles.find_one({"url": url})
    body = await _read_body(url, fallback_art=art)
    if not body:
        return f"{_header(title or url, source, url)}\n\n<i>Couldn't read that source.</i>"
    prompt = f"{_MATH_PROMPT}TITLE: {title}\nSOURCE: {source}\nTEXT:\n{body}"
    return await _groq_breakdown(
        title, source, url, prompt, task="summarisemath", model=_reasoning_model()
    )


_STOPWORDS = {
    "the", "and", "for", "with", "what", "whats", "which", "that", "this", "from",
    "are", "was", "were", "did", "does", "has", "have", "had", "any", "new", "about",
    "into", "how", "why", "who", "when", "where", "their", "they", "them", "out",
    "latest", "recent", "tell", "show", "give", "list", "find", "you",
}


def _keywords(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9.\-]{2,}", text.lower())
    return [w for w in dict.fromkeys(words) if w not in _STOPWORDS][:8]


async def search_articles(query: str, limit: int = 10) -> str:
    """Keyword search over stored articles; returns a numbered HTML list."""
    query = (query or "").strip()
    if not query:
        return "<i>Usage: /search &lt;keywords&gt;</i>"
    regex = re.escape(query)
    cursor = (
        articles.find(
            {"$or": [
                {"title": {"$regex": regex, "$options": "i"}},
                {"summary": {"$regex": regex, "$options": "i"}},
            ]},
            {"title": 1, "url": 1, "source": 1, "score": 1},
        )
        .sort([("score", -1), ("fetched_at", -1)])
        .limit(limit)
    )
    rows = [d async for d in cursor]
    if not rows:
        return f"<i>No articles match “{_html_escape(query)}”.</i>"
    out = [f"<b>Results for “{_html_escape(query)}”</b>", ""]
    for i, d in enumerate(rows, 1):
        score = d.get("score")
        sc = f" · {score}/10" if score is not None else ""
        out.append(f"{i}. <b>{_html_escape(d.get('title') or d['url'])}</b>")
        out.append(f"<i>{_html_escape(d.get('source',''))}{sc}</i>")
        out.append(_html_escape(d["url"]))
        out.append("")
    return "\n".join(out).rstrip()


async def answer_question(question: str) -> str:
    """RAG over stored articles: retrieve relevant ones, answer with citations."""
    question = (question or "").strip()
    if not question:
        return "<i>Usage: /ask &lt;your question&gt;</i>"

    kws = _keywords(question)
    rows: list[dict] = []
    if kws:
        regexes = [{"title": {"$regex": re.escape(k), "$options": "i"}} for k in kws]
        regexes += [{"summary": {"$regex": re.escape(k), "$options": "i"}} for k in kws]
        cursor = (
            articles.find({"$or": regexes})
            .sort([("score", -1), ("fetched_at", -1)])
            .limit(15)
        )
        rows = [d async for d in cursor]
    if not rows:
        # Fall back to recent high-scoring items so /ask still has context.
        cursor = articles.find({"score": {"$ne": None}}).sort(
            [("fetched_at", -1)]
        ).limit(15)
        rows = [d async for d in cursor]
    if not rows:
        return "<i>No articles in the database yet to answer from.</i>"

    ctx_lines = []
    for i, d in enumerate(rows, 1):
        excerpt = (d.get("brief") or d.get("summary") or "").strip()
        ctx_lines.append(
            f"[{i}] {d.get('title','')} ({d.get('source','')})\n"
            f"    {excerpt[:300]}\n    {d.get('url','')}"
        )
    context = "\n".join(ctx_lines)

    prompt = (
        "Answer the user's question using ONLY the article context below. "
        "Cite sources inline as [1], [2] matching the numbered list. "
        "If the context doesn't contain the answer, say so plainly — do not invent. "
        "Plain text only, no markdown or HTML tags.\n\n"
        f"QUESTION: {question}\n\n"
        f"ARTICLES:\n{context}"
    )

    try:
        answer = await _chat(
            [{"role": "user", "content": prompt}],
            task="ask",
            model=_reasoning_model(),
            temperature=0.3,
        )
    except Exception as e:
        log.warning("answer_question Groq call failed: %s", e)
        return "<i>Couldn't answer right now — try again in a moment.</i>"

    # Append a compact source list for the citations.
    srcs = "\n".join(
        f"[{i}] {_html_escape(d['url'])}" for i, d in enumerate(rows, 1)
    )
    return f"{_html_escape(answer)}\n\n<b>Sources</b>\n{srcs}"


async def usage_summary(days: int = 7) -> dict:
    """Aggregate llm_usage over the last N days: totals + per-task + per-model."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    match = {"$match": {"ts": {"$gte": since}}}

    by_task = [
        d async for d in llm_usage.aggregate([
            match,
            {"$group": {
                "_id": "$task",
                "calls": {"$sum": 1},
                "tokens": {"$sum": "$total_tokens"},
                "cost": {"$sum": "$est_cost_usd"},
            }},
            {"$sort": {"cost": -1}},
        ])
    ]
    by_model = [
        d async for d in llm_usage.aggregate([
            match,
            {"$group": {
                "_id": "$model",
                "calls": {"$sum": 1},
                "tokens": {"$sum": "$total_tokens"},
                "cost": {"$sum": "$est_cost_usd"},
            }},
            {"$sort": {"cost": -1}},
        ])
    ]
    return {
        "days": days,
        "total_calls": sum(d["calls"] for d in by_task),
        "total_tokens": sum(d["tokens"] for d in by_task),
        "total_cost_usd": round(sum(d["cost"] for d in by_task), 6),
        "by_task": by_task,
        "by_model": by_model,
    }
