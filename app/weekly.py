"""Weekly personalized report generator (Phase 3, business-first).

The paid headline value (NEXT_STEPS §1): a profile-conditioned WEEKLY synthesis of
the week's already-scored items — NOT a recap of the dailies. Its job over the daily
is *pattern + connection + "so what for you"*: connect related items into story arcs,
name the one thing to watch, and give a role-specific talking point.

Grounding contract (anti-hallucination, NEXT_STEPS §10.1):
  - The model is given a numbered list of the week's items and may reference them ONLY
    by their [n] marker. It is told to invent nothing.
  - The model NEVER emits URLs. The Sources section is rendered programmatically from
    the items the model actually cited, so every link is real and correct.
  - `verify_citations` checks every [n] used is a valid item index — a structural
    grounding gate. (Deeper figure/name/date checking is a later QA layer, §10.)

This module is delivery-agnostic: `generate_weekly` returns a `WeeklyReport`; render
it to Telegram HTML for the admin-only test now, to PDF (WeasyPrint) in Phase 3.2.

Reuses `_chat` (usage logging, retries, model fallback) — never calls Groq directly.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from app.config import local_today, settings
from app.pipeline import _chat, _html_escape, _reasoning_model
from app.profiles import category_weights, profile_brief, validate_profile

log = logging.getLogger(__name__)

# How many days of items the weekly synthesizes over, and a soft ceiling on items
# fed to the generator (cost + focus — the week rarely has more strong items).
WEEKLY_LOOKBACK_DAYS = 7
MAX_WEEK_ITEMS = 40

# The weekly is a SELECTIVE synthesis, not a recap. We pick the SELECT_TOP_N items most
# relevant to THIS reader (from the whole week) and feed only those to the generator, which
# synthesizes them into a few connected arcs. Pre-selecting per reader is what forces
# differentiation — contrasting profiles get different item pools, not just different
# framing of the same pool. Kept small so each featured item gets real depth, not a one-liner.
SELECT_TOP_N = 7

_CITE_RE = re.compile(r"\[(\d+)\]")


@dataclass
class WeeklyReport:
    """The output of one generation pass. `body` is the model's markdown (no URLs);
    `cited` is the set of 1-based item indices it referenced; `sources` is the
    rendered, link-bearing source list for exactly those items, in citation order."""
    profile_key: str
    body: str
    cited: list[int]
    items: list[dict]
    model: str
    profile: dict = field(default_factory=dict)


def _fmt_date(published) -> str:
    if not isinstance(published, datetime):
        return ""
    dt = published if published.tzinfo else published.replace(tzinfo=timezone.utc)
    return dt.strftime("%b %d")


def _format_items(items: list[dict]) -> str:
    """Numbered context block the model cites by [n]. 1-based to match human reading
    and the [n] markers we ask for."""
    lines: list[str] = []
    for n, it in enumerate(items, 1):
        cat = (it.get("category") or "—").strip() or "—"
        date = _fmt_date(it.get("published"))
        head = f"[{n}] ({cat}) {(it.get('title') or '').strip()} — {it.get('source', '?')}"
        if date:
            head += f", {date}"
        lines.append(head)
        brief = (it.get("brief") or it.get("summary") or "").strip()
        if brief:
            lines.append(f"    {brief}")
    return "\n".join(lines)


_SYSTEM = (
    "You are a sharp AI analyst writing a SHORT weekly intelligence briefing for ONE named "
    "reader, described below. This is not a newsletter blast and not a recap — it is a "
    "selective, opinionated synthesis written for this one person.\n\n"
    "HARD RULES:\n"
    "1. GROUNDING — STRICT. Use ONLY the numbered items. CRITICAL: every number, percentage, "
    "dollar figure, date, product name, and quote MUST appear verbatim in an item. Do NOT "
    "estimate, extrapolate, or introduce a market-size or spend figure that isn't explicitly "
    "stated in an item — inventing a punchy statistic is the worst failure mode. When unsure of "
    "a figure, leave it out. If the week is thin, say so plainly.\n"
    "2. SYNTHESIZE, DON'T ENUMERATE. The items are already the few most relevant to this "
    "reader. Do NOT walk through them one by one. Group them into 2-3 connected arcs; if an "
    "item doesn't fit an arc, drop it rather than pad. Depth on what matters beats coverage.\n"
    "3. PERSONALIZE. Items are pre-ordered by relevance to this reader; the framing must fit "
    "their role. A different reader would get a different report. If it would read the same "
    "for a sales rep and a CTO, you have failed.\n"
    "4. CITE by [n] marker inline (e.g. \"two labs shipped agents [3][7]\"). Never write URLs.\n"
    "5. BE SPECIFIC. Lead with the concrete fact from the item — the actual number, name, "
    "model, capability, or dollar figure. \"Anthropic raised $65B at a $965B valuation [1]\" — "
    "NOT \"a major funding round signals growth.\" Every sentence should be one that's only "
    "true because of THIS week's items. Delete any sentence that could appear in any week.\n"
    "6. THE 'SO WHAT' MUST BE SHARP AND ROLE-SPECIFIC. Give a concrete consequence, decision, "
    "or angle for this reader — what changes for them, what to do, what to say to a customer or "
    "the board. Not 'stay informed', not 'this could have implications'. Make a real call.\n"
    "7. VOICE: confident and declarative, not hedgy or corporate. BANNED phrases (and anything "
    "like them): 'it's essential to stay informed', 'stay ahead of the curve', 'rapidly "
    "evolving landscape', 'will likely have significant implications', 'worth monitoring', "
    "'increasingly important', 'in today's fast-paced world', 'navigate the complexities'. "
    "No throat-clearing. Match the reader's fluency level for jargon.\n\n"
    "FORMAT (markdown, in this order, ~400-550 words total — tight beats padded):\n"
    "**The week in one line** — one sentence naming the actual through-line (specific, not "
    "'a flurry of launches').\n"
    "**What connected** — 2-3 short paragraphs, each tying a few related items ([n] cites) into "
    "one arc, leading with concrete specifics and ending on the sharp 'so what' for this reader.\n"
    "**The one thing to watch** — the single most important forward-looking development for "
    "this reader, with a concrete reason it matters to them.\n"
    "**Your talking point** — one sharp, specific sentence they could say this week that a peer "
    "who DIDN'T read the news couldn't have said. A real claim or angle, never a platitude.\n"
    "Do not add a sources/links section — it is appended automatically."
)


def _relevance(it: dict, cats: dict[str, float]) -> float:
    """Per-reader relevance: the item's daily score scaled by how much this reader
    cares about its category. Used to ORDER items in the prompt so the reader's most
    relevant items lead — which is what makes contrasting profiles diverge."""
    w = cats.get((it.get("category") or "").strip(), 1.0)
    return float(it.get("score", 0) or 0) * w


def order_for_profile(profile: dict, items: list[dict]) -> list[dict]:
    """Stable-sort the week's items by descending relevance to this profile. Stable so
    same-relevance items keep their recency order (collect_week is recent-first).
    Relevance = daily score × this reader's category weight, so a reader's preferred
    categories rise, but a genuinely big story (high score) in a non-preferred category
    can still outrank a mediocre one in a preferred category."""
    cats = category_weights(profile)
    return sorted(items, key=lambda it: _relevance(it, cats), reverse=True)


def select_for_profile(profile: dict, items: list[dict], n: int = SELECT_TOP_N) -> list[dict]:
    """The top-`n` most relevant items for THIS reader, chosen from the WHOLE week. This
    is the personalization lever: different profiles get different item pools."""
    return order_for_profile(profile, items)[:n]


def _build_messages(profile: dict, items: list[dict]) -> list[dict]:
    cats = category_weights(profile)
    boosted = sorted([c for c, w in cats.items() if w > 1.0])
    week_label = (
        f"{(local_today() - timedelta(days=WEEKLY_LOOKBACK_DAYS)).isoformat()} to "
        f"{local_today().isoformat()}"
    )
    user = (
        f"READER PROFILE\n{profile_brief(profile)}\n\n"
        f"This reader most wants: {', '.join(boosted) or 'no strong preference'} "
        f"(weight these categories higher when choosing what to feature, but cover the "
        f"week's genuinely biggest stories regardless).\n\n"
        f"THE MOST RELEVANT ITEMS FOR THIS READER ({week_label}) — the top {len(items)} "
        f"from the week's digests, pre-selected for them and ordered most-relevant first:\n"
        f"{_format_items(items)}\n\n"
        f"Write the weekly briefing for this reader now."
    )
    return [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": user},
    ]


def extract_citations(body: str, n_items: int) -> tuple[list[int], list[int]]:
    """Return (valid_cited, invalid_cited): 1-based [n] markers found in the body that
    are / are not within 1..n_items. Order-preserving, de-duplicated."""
    valid: list[int] = []
    invalid: list[int] = []
    seen: set[int] = set()
    for m in _CITE_RE.findall(body):
        v = int(m)
        if v in seen:
            continue
        seen.add(v)
        (valid if 1 <= v <= n_items else invalid).append(v)
    return valid, invalid


async def generate_weekly(
    profile: dict,
    items: list[dict],
    *,
    profile_key: str = "custom",
    model: str | None = None,
) -> WeeklyReport:
    """One profile-conditioned synthesis pass over the week's items. `items` must be
    the already-scored/briefed week (from `collect_week_business` or a fixture);
    order is preserved as the [n] index space. Profile is validated first."""
    profile = validate_profile(profile, edition="business")
    if not items:
        raise ValueError("generate_weekly needs at least one week item")
    # Pick the most-relevant items for THIS reader from the whole week, then feed only
    # those (ordered most-relevant first; the [n] index space is per-report).
    items = select_for_profile(profile, items[:MAX_WEEK_ITEMS], SELECT_TOP_N)
    msgs = _build_messages(profile, items)
    # Reasoning model by default — it writes a far sharper, less boilerplate synthesis
    # than 70B. Two known risks, both guarded: (a) it occasionally returns empty (its
    # answer lands inside the stripped <think> block) -> fall back to 70B; (b) it writes
    # confidently and can fabricate a figure -> rule 1 forbids new numbers, and the QA
    # grounding judge (Phase 3.3) is the real catch.
    chosen_model = model or _reasoning_model()
    body = await _chat(msgs, task="weekly_business", model=chosen_model, temperature=0.4)
    valid, invalid = extract_citations(body, len(items))
    # Retry once on an unusable first pass (only when the caller didn't pin a model):
    #   - empty/very short  -> reasoning model returned blank (<think>-only); use 70B.
    #   - zero citations     -> it wrote prose but dropped the [n] markers, which also
    #                           empties the Sources list; retry with an explicit reminder
    #                           (keep the sharper model unless it was the empty case).
    if not model and (len(body.split()) < 120 or not valid):
        empty = len(body.split()) < 120
        retry_model = settings.groq_model if empty else chosen_model
        log.warning("weekly [%s]: weak first pass (words=%d, cited=%d); retrying on %s",
                    profile_key, len(body.split()), len(valid), retry_model)
        reminder = {"role": "system", "content": "Reminder: follow the format exactly — cite "
                    "every item you use inline with its [n] marker (e.g. [3]), and write "
                    "400-550 words."}
        body = await _chat(msgs + [reminder], task="weekly_business",
                           model=retry_model, temperature=0.4)
        chosen_model = retry_model
        valid, invalid = extract_citations(body, len(items))
    if invalid:
        log.warning("weekly [%s]: %d out-of-range citations %s (n_items=%d)",
                    profile_key, len(invalid), invalid, len(items))
    return WeeklyReport(
        profile_key=profile_key, body=body.strip(), cited=valid,
        items=items, model=chosen_model, profile=profile,
    )


def _item_key(it: dict) -> str:
    return it.get("_id") or it.get("url") or ""


def cited_keys(report: WeeklyReport) -> set[str]:
    """The identities (item _id/url) of the items the report featured. Identity-based,
    NOT index-based, because items are ordered per-profile so [n] means different items
    in different reports."""
    return {_item_key(report.items[n - 1]) for n in report.cited
            if 1 <= n <= len(report.items)}


def featured_overlap(a: WeeklyReport, b: WeeklyReport) -> float:
    """Jaccard overlap of the two reports' cited-ITEM sets — the swap-test metric
    (NEXT_STEPS §10.3). Two contrasting profiles fed the same week should feature
    substantially different items; a high overlap means personalization is weak."""
    sa, sb = cited_keys(a), cited_keys(b)
    if not sa and not sb:
        return 1.0
    return round(len(sa & sb) / len(sa | sb), 2)


def verify_citations(report: WeeklyReport) -> dict:
    """Structural grounding gate (NEXT_STEPS §10.1): every [n] the model used must map
    to a real item. Returns a verdict dict; `ok` is False if it referenced a
    nonexistent item or cited nothing at all (a recap with no synthesis)."""
    valid, invalid = extract_citations(report.body, len(report.items))
    return {
        "ok": not invalid and bool(valid),
        "cited_count": len(valid),
        "invalid": invalid,
        "coverage": round(len(valid) / max(1, len(report.items)), 2),
    }


# --- rendering ----------------------------------------------------------------
_MD_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")


def _sources_block(report: WeeklyReport) -> list[dict]:
    """The link-bearing source list for exactly the items the model cited, in citation
    order. Built from the items, NOT the model output — so links are always real."""
    out = []
    for n in report.cited:
        it = report.items[n - 1]
        out.append({"n": n, "title": (it.get("title") or it.get("url") or "").strip(),
                    "url": it.get("url", ""), "source": it.get("source", "")})
    return out


def render_weekly_telegram_html(report: WeeklyReport) -> str:
    """Render to Telegram HTML for the admin-only test send. Converts **bold** ->
    <b>, escapes the rest, and appends the real Sources list. (PDF rendering is
    Phase 3.2 — this is just for in-Telegram review.)"""
    def line(raw: str) -> str:
        # escape first, then re-introduce bold from the original markers
        parts = _MD_BOLD_RE.split(raw)
        # split keeps non-bold and bold segments alternating: even=plain, odd=bold
        rebuilt = []
        for i, seg in enumerate(parts):
            esc = _html_escape(seg)
            rebuilt.append(f"<b>{esc}</b>" if i % 2 else esc)
        return "".join(rebuilt)

    header = f"<b>🧪 Weekly (TEST) — {report.profile_key}</b>"
    body_html = "\n".join(line(ln) for ln in report.body.splitlines())
    out = [header, "", body_html, "", "<b>Sources</b>"]
    for s in _sources_block(report):
        title = _html_escape(s["title"])
        out.append(f"[{s['n']}] {title}\n{s['url']}")
    return "\n".join(out).rstrip() + "\n"


# --- PDF / HTML report rendering ---------------------------------------------
# Section headers the generator emits as **bold** at a line start. We split the body
# on them so each becomes a styled block; the first ("...one line") is the lede.
_SECTION_RE = re.compile(r"(?m)^[ \t>*]*\*\*(.+?)\*\*[ \t:—–-]*")


_CITE_RUN_RE = re.compile(r"(?:\s*\[\d+\])+")


def _parse_sections(body: str) -> list[tuple[str, str]]:
    """Split the generator's markdown into (header, content) blocks on the bold section
    markers, merging consecutive blocks that repeat a header (the model sometimes emits
    '**What connected**' once per arc). Text before the first marker becomes headerless."""
    marks = list(_SECTION_RE.finditer(body))
    if not marks:
        return [("", body.strip())]
    raw: list[tuple[str, str]] = []
    pre = body[: marks[0].start()].strip()
    if pre:
        raw.append(("", pre))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        raw.append((m.group(1).strip(), body[m.end():end].strip()))
    merged: list[tuple[str, str]] = []
    for header, content in raw:
        if merged and header and merged[-1][0].lower() == header.lower():
            prev_h, prev_c = merged[-1]
            merged[-1] = (prev_h, (prev_c + "\n\n" + content).strip())
        else:
            merged.append((header, content))
    return merged


def _inline_html(text: str) -> str:
    """Escape, turn [n] markers into superscript source links, and convert leftover
    **bold** to <strong>. A run of adjacent citations ([5][7]) collapses into ONE
    superscript with comma-separated links so it doesn't read as a single number '57'."""
    out = _html_escape(text)

    def _run(m: re.Match) -> str:
        nums = re.findall(r"\d+", m.group(0))
        links = ",".join(f'<a href="#s{n}">{n}</a>' for n in nums)
        return f"<sup>{links}</sup>"

    out = _CITE_RUN_RE.sub(_run, out)
    out = _MD_BOLD_RE.sub(r"<strong>\1</strong>", out)
    return out


def _paragraphs_html(content: str) -> str:
    return "".join(
        f"<p>{_inline_html(p)}</p>"
        for p in re.split(r"\n\s*\n", content) if p.strip()
    )


def _profile_label(profile: dict) -> str:
    """Short human label for the masthead, e.g. 'Sales / business development · New to it'."""
    from app.profiles import BUSINESS_QUESTIONS
    role = BUSINESS_QUESTIONS["role"][1].get(profile.get("role", ""), "")
    depth = BUSINESS_QUESTIONS["depth"][1].get(profile.get("depth", ""), "")
    return " · ".join(p for p in (role, depth) if p)


_REPORT_CSS = """
@page {
  size: A4; margin: 19mm 17mm 17mm;
  @bottom-center { content: "AI for Professionals — Weekly Briefing";
    font-size: 7.5pt; color: #b8b8b8; letter-spacing: .3px; }
  @bottom-right { content: counter(page) " / " counter(pages);
    font-size: 8pt; color: #b8b8b8; }
}
* { box-sizing: border-box; }
body { font-family: -apple-system, "Helvetica Neue", Helvetica, Arial, sans-serif;
  color: #1c1c1e; font-size: 10.7pt; line-height: 1.55; margin: 0; }
.masthead { border-bottom: 2.5px solid #4f46e5; padding-bottom: 11px; margin-bottom: 4px; }
.masthead .kicker { font-size: 8pt; font-weight: 700; letter-spacing: 1.6px;
  text-transform: uppercase; color: #4f46e5; margin-bottom: 5px; }
.masthead h1 { font-size: 22pt; line-height: 1.12; margin: 0; color: #111; font-weight: 800; }
.masthead .meta { color: #6b7280; font-size: 9pt; margin-top: 7px; }
.masthead .meta b { color: #374151; font-weight: 600; }
.lede { font-size: 13.5pt; line-height: 1.42; color: #312e81; font-weight: 500;
  margin: 20px 0 8px; }
h2 { font-size: 11.5pt; font-weight: 700; color: #4f46e5; margin: 21px 0 7px;
  padding-bottom: 4px; border-bottom: 1px solid #eceaf6; }
p { margin: 0 0 10px; }
sup { line-height: 0; }
sup a { color: #4f46e5; text-decoration: none; font-weight: 700; font-size: 7.5pt;
  padding: 0 1px; }
.watch { background: #f7f7fb; border-left: 3px solid #4f46e5; border-radius: 3px;
  padding: 11px 14px; margin: 8px 0; }
.watch h2 { margin-top: 0; border: none; padding: 0; }
.sources { margin-top: 26px; border-top: 1px solid #e5e7eb; padding-top: 9px; }
.sources .h { font-size: 8pt; font-weight: 700; letter-spacing: 1.2px;
  text-transform: uppercase; color: #9ca3af; margin-bottom: 9px; }
.src { font-size: 8.6pt; line-height: 1.4; margin-bottom: 7px; color: #4b5563; }
.src .n { color: #4f46e5; font-weight: 700; margin-right: 3px; }
.src .t { color: #1f2937; font-weight: 600; }
.src a { color: #2563eb; text-decoration: none; word-break: break-all; }
"""


def render_weekly_html(report: WeeklyReport) -> str:
    """Render the report to a self-contained, print-ready HTML document. Engine-agnostic
    (also the basis for an emailed HTML version later); render_weekly_pdf feeds this to
    WeasyPrint. Sources are built from the cited items, so every link is real."""
    today = local_today()
    week_range = (f"{(today - timedelta(days=WEEKLY_LOOKBACK_DAYS)).strftime('%b %d')} – "
                  f"{today.strftime('%b %d, %Y')}")
    blocks: list[str] = []
    for header, content in _parse_sections(report.body):
        if not (header or content):
            continue
        low = header.lower()
        if "one line" in low or (not header and not blocks):
            blocks.append(f'<p class="lede">{_inline_html(content or header)}</p>')
        elif "watch" in low:
            blocks.append(f'<div class="watch"><h2>{_html_escape(header)}</h2>'
                          f"{_paragraphs_html(content)}</div>")
        elif header:
            blocks.append(f"<h2>{_html_escape(header)}</h2>{_paragraphs_html(content)}")
        else:
            blocks.append(_paragraphs_html(content))

    srcs = "".join(
        f'<div class="src" id="s{s["n"]}"><span class="n">[{s["n"]}]</span>'
        f'<span class="t">{_html_escape(s["title"])}</span>'
        f'{" — " + _html_escape(s["source"]) if s["source"] else ""}<br>'
        f'<a href="{_html_escape(s["url"])}">{_html_escape(s["url"])}</a></div>'
        for s in _sources_block(report)
    )
    sources_html = (f'<div class="sources"><div class="h">Sources</div>{srcs}</div>'
                    if srcs else "")
    label = _html_escape(_profile_label(report.profile))
    return (
        f'<!doctype html><html><head><meta charset="utf-8">'
        f"<style>{_REPORT_CSS}</style></head><body>"
        f'<div class="masthead"><div class="kicker">AI for Professionals · Weekly</div>'
        f"<h1>Your Week in AI</h1>"
        f'<div class="meta">{week_range}'
        f'{" &nbsp;·&nbsp; Prepared for <b>" + label + "</b>" if label else ""}</div></div>'
        f'{"".join(blocks)}{sources_html}</body></html>'
    )


def render_weekly_pdf(report: WeeklyReport) -> bytes:
    """Render the report to PDF bytes via WeasyPrint. Imported lazily so app.weekly stays
    importable where WeasyPrint's system libs (pango/cairo/glib) aren't installed (e.g.
    the current prod image — see requirements-dev.txt)."""
    from weasyprint import HTML  # lazy: needs system libs
    return HTML(string=render_weekly_html(report)).write_pdf()


# --- persistence (reports collection) ----------------------------------------
def _build_report_doc(
    report: WeeklyReport, *, week_start: str, week_end: str, recipient: str,
    edition: str = "business", qa: dict | None = None,
    pdf: bytes | None = None, pdf_error: str | None = None,
) -> dict:
    """Build the `reports` document for a generated weekly (pure — no DB, no clock, so it's
    unit-testable). `_id` is "<edition>:<recipient>:<week_end>" so re-generating upserts.
    `article_ids` links the report to the exact source items it cited."""
    article_ids = [report.items[n - 1].get("_id") for n in report.cited
                   if 1 <= n <= len(report.items)]
    doc = {
        "_id": f"{edition}:{recipient}:{week_end}",
        "edition": edition,
        "recipient": recipient,        # synthetic profile_key now; real user id/chat later
        "profile_key": report.profile_key,
        "profile": report.profile,     # the questionnaire answers used
        "week_start": week_start,
        "week_end": week_end,
        "model": report.model,
        "body": report.body,
        "cited": report.cited,
        "article_ids": article_ids,
        "sources": _sources_block(report),
        "word_count": len(report.body.split()),
        "pdf": pdf,                    # bytes -> BSON binary; None if render failed/unavailable
        "pdf_size": len(pdf) if pdf else 0,
        "pdf_error": pdf_error,
    }
    if qa is not None:
        doc["qa"] = {
            "passed": qa.get("passed"),
            "grounding": (qa.get("grounding") or {}).get("verdict"),
            "rubric_scores": (qa.get("rubric") or {}).get("scores"),
            "content_ok": (qa.get("content") or {}).get("ok"),
        }
    return doc


async def persist_report(
    report: WeeklyReport, *, week_start: str | None = None, week_end: str | None = None,
    recipient: str | None = None, edition: str = "business", qa: dict | None = None,
) -> str:
    """Render the report to PDF and upsert it into the `reports` collection. Writes to the
    active DB (dev by default; prod only when APP_ENV=prod). PDF render is best-effort — if
    WeasyPrint's libs are missing (e.g. current prod image) the doc is still stored with the
    body/sources and pdf=None + pdf_error, so nothing is lost. Returns the report `_id`."""
    from app.db import reports

    week_start = week_start or (local_today() - timedelta(days=WEEKLY_LOOKBACK_DAYS)).isoformat()
    week_end = week_end or local_today().isoformat()
    recipient = recipient or report.profile_key

    pdf: bytes | None = None
    pdf_error: str | None = None
    try:
        pdf = render_weekly_pdf(report)
    except Exception as e:  # noqa: BLE001 - render needs system libs; never block the save
        pdf_error = str(e)
        log.warning("persist_report: PDF render failed for %s: %s", recipient, e)

    doc = _build_report_doc(report, week_start=week_start, week_end=week_end,
                            recipient=recipient, edition=edition, qa=qa,
                            pdf=pdf, pdf_error=pdf_error)
    doc["generated_at"] = datetime.now(timezone.utc)
    await reports.update_one({"_id": doc["_id"]}, {"$set": doc}, upsert=True)
    log.info("persisted weekly report %s (pdf=%dB)", doc["_id"], doc["pdf_size"])
    return doc["_id"]


async def get_report(report_id: str) -> dict | None:
    from app.db import reports
    return await reports.find_one({"_id": report_id})


async def list_reports(recipient: str | None = None, limit: int = 20) -> list[dict]:
    """Recent reports (PDF binary omitted), most-recent week first; optionally for one recipient."""
    from app.db import reports
    q = {"recipient": recipient} if recipient else {}
    return [d async for d in reports.find(q, {"pdf": 0}).sort("week_end", -1).limit(limit)]


# --- week-item collection (DB read; isolated to dev DB unless APP_ENV=prod) ----
async def collect_week_business(days: int = WEEKLY_LOOKBACK_DAYS) -> list[dict]:
    """Pull the items that appeared in the business daily over the last `days` from
    the digests' `article_ids`, deduped, most-recent first. Read-only. Honors the
    active DB (dev by default; prod only when APP_ENV=prod)."""
    from app.db import articles_business, digests_business

    since = (local_today() - timedelta(days=days)).isoformat()
    ids: list[str] = []
    seen: set[str] = set()
    async for d in digests_business.find({"_id": {"$gte": since}}).sort("_id", -1):
        for aid in d.get("article_ids", []):
            if aid not in seen:
                seen.add(aid)
                ids.append(aid)
    if not ids:
        return []
    by_id = {doc["_id"]: doc async for doc in articles_business.find({"_id": {"$in": ids}})}
    # preserve digest order (most-recent day first), keep only items with a brief
    items = [by_id[i] for i in ids if i in by_id and (by_id[i].get("brief") or "").strip()]
    return items
