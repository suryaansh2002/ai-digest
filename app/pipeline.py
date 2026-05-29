import asyncio
import json
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import yaml
from groq import AsyncGroq
from pymongo import UpdateOne

from app import telegram
from app.config import settings
from app.db import articles, digests
from app.sources import (
    fetch_article_text,
    fetch_arxiv,
    fetch_hn,
    fetch_medium_tag,
    fetch_rss,
    fetch_scrape,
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
    if not items:
        return []
    ids = [it["_id"] for it in items]
    cursor = articles.find({"_id": {"$in": ids}}, {"_id": 1})
    existing = {doc["_id"] async for doc in cursor}
    return [it for it in items if it["_id"] not in existing]


async def rank(items: list[dict], client: AsyncGroq) -> list[dict]:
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
        "Score each item from 0 to 10 (integers only) for relevance against the interests below.\n"
        "Judge on substance, not how verbose the title is — a major model release or lab "
        "announcement with a terse title still rates highly if it matters.\n"
        "Be strict; reserve 8-10 for unusually substantive items.\n\n"
        f"INTERESTS:\n{INTERESTS}\n\n"
        f"ITEMS:\n{listing}\n\n"
        'Respond as JSON: {"scores": [{"i": 0, "score": 7}, ...]} with an entry for every item.'
    )

    try:
        resp = await client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        raw = resp.choices[0].message.content or "{}"
        data = json.loads(raw)
        scores = {int(s["i"]): int(s["score"]) for s in data.get("scores", [])}
    except Exception as e:
        log.warning("rank() failed, defaulting all scores to 5: %s", e)
        scores = {}

    for i, it in enumerate(items):
        it["score"] = scores.get(i, 5)

    items.sort(key=lambda x: x.get("score", 0), reverse=True)
    return items


async def summarize(items: list[dict], client: AsyncGroq) -> list[dict]:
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
        resp = await client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.3,
        )
        raw = resp.choices[0].message.content or "{}"
        data = json.loads(raw)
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
    today = date.today().isoformat()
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
    client = AsyncGroq(api_key=settings.groq_api_key)

    raw_items = await gather_all()
    log.info("gathered %d items", len(raw_items))

    new_items = await dedupe_against_db(raw_items)
    log.info("%d new after dedupe", len(new_items))
    if not new_items:
        return {"status": "no_new"}

    now = datetime.now(timezone.utc)
    docs = []
    for it in new_items:
        docs.append(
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
        )
    try:
        await articles.insert_many(docs, ordered=False)
    except Exception as e:
        log.warning("insert_many partial failure (likely dupes): %s", e)

    cutoff = now - timedelta(hours=settings.lookback_hours)

    def _recent(it: dict) -> bool:
        pub = it.get("published")
        if pub is None:
            return True
        if pub.tzinfo is None:
            pub = pub.replace(tzinfo=timezone.utc)
        return pub >= cutoff

    recent = [it for it in new_items if _recent(it)]
    log.info("%d items in lookback window", len(recent))

    ranked = await rank(recent, client)

    qualifying = [it for it in ranked if it.get("score", 0) >= settings.min_score]
    top = qualifying[: settings.top_n]
    dropped_tail = max(0, len(qualifying) - settings.top_n)
    log.info(
        "scoring: qualifying=%d (>=%d), kept=%d, dropped_tail=%d, top_n=%d",
        len(qualifying),
        settings.min_score,
        len(top),
        dropped_tail,
        settings.top_n,
    )

    top = await summarize(top, client)

    if top:
        ops = [
            UpdateOne(
                {"_id": it["_id"]},
                {"$set": {"score": it.get("score"), "brief": it.get("brief"), "sent": True}},
            )
            for it in top
        ]
        await articles.bulk_write(ops, ordered=False)

    today_iso = date.today().isoformat()
    md = render_md(top)
    stats = {
        "gathered": len(raw_items),
        "new_after_dedupe": len(new_items),
        "in_lookback": len(recent),
        "qualifying": len(qualifying),
        "kept": len(top),
        "dropped_tail": dropped_tail,
        "min_score": settings.min_score,
        "top_n": settings.top_n,
    }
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


async def summarise_digest_item(n: int = 1) -> str:
    """Read the full article for item N of the latest digest and return an
    HTML-formatted detailed breakdown ready to send to Telegram."""
    digest = await _latest_digest()
    if not digest:
        return "<i>No digest available yet. Run /run first.</i>"

    ids = digest.get("article_ids") or []
    if not ids:
        return "<i>The latest digest has no items to summarise.</i>"

    if n < 1 or n > len(ids):
        return (
            f"<i>Item {n} is out of range — the latest digest "
            f"({digest['_id']}) has {len(ids)} items. Pick 1–{len(ids)}.</i>"
        )

    art = await articles.find_one({"_id": ids[n - 1]})
    if not art:
        return "<i>That article is no longer in the database.</i>"

    url = art["url"]
    title = art.get("title") or url
    source = art.get("source", "")

    body = await fetch_article_text(url)
    if not body or len(body) < 200:
        # Fall back to the stored excerpt / brief if the page couldn't be read.
        body = (art.get("summary") or "") + "\n\n" + (art.get("brief") or "")
        body = body.strip()
        if not body:
            return (
                f"<b>{_html_escape(title)}</b>\n{_html_escape(url)}\n\n"
                "<i>Couldn't read the full article and no excerpt is available.</i>"
            )

    client = AsyncGroq(api_key=settings.groq_api_key)
    prompt = (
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
        f"TITLE: {title}\n"
        f"SOURCE: {source}\n"
        f"ARTICLE TEXT:\n{body}"
    )

    try:
        resp = await client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        summary = (resp.choices[0].message.content or "").strip()
    except Exception as e:
        log.warning("summarise_digest_item Groq call failed: %s", e)
        return (
            f"<b>{_html_escape(title)}</b>\n{_html_escape(url)}\n\n"
            "<i>Summarisation failed — try again in a moment.</i>"
        )

    header = f"<b>{_html_escape(title)}</b>\n<i>{_html_escape(source)}</i>\n{_html_escape(url)}"
    return f"{header}\n\n{_html_escape(summary)}"
