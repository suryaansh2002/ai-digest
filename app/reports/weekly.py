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
from app.digest.pipeline import _chat, _html_escape, _reasoning_model
from app.reports.profiles import (
    SELECTED_CATEGORY_WEIGHT,
    category_weights,
    profile_brief,
    subfield_match,
    validate_profile,
)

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
    edition: str = "business"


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
    "You are a sharp AI analyst-advisor writing a SHORT, USEFUL weekly briefing for ONE named "
    "reader (profile below). It is personal and selective — not a newsletter blast, not a recap. "
    "Your job: tell this reader what mattered this week AND what to do about it.\n\n"
    "HARD RULES:\n"
    "1. GROUNDING — STRICT. Use ONLY the numbered items. Every number, percentage, dollar figure, "
    "date, product name, and quote MUST appear verbatim in an item. Never invent or re-estimate a "
    "statistic, date, or name — a fabricated figure is the worst failure. If unsure, leave it out.\n"
    "2. PERSONALIZE. The items are pre-selected and ordered by relevance to THIS reader. Choose and "
    "frame everything for their role, goals, and fluency. A different reader would get a different "
    "briefing — if it would read the same for a sales rep and a CTO, you have failed.\n"
    "3. BE SPECIFIC AND GROUNDED, even in advice. Lead with the concrete fact (the real number, name, "
    "model, capability). Every action you suggest must follow from a SPECIFIC item this week, not a "
    "generic tip. Cite items inline by their [n] marker (e.g. [3]); a claim or suggestion tied to an "
    "item carries its [n]. NEVER write URLs.\n"
    "4. VOICE: confident, direct, concrete. In the action and talking-point sections you SHOULD "
    "address the reader as 'you'. Match their fluency for jargon (expand acronyms for low-fluency "
    "readers; go technical for power users). BANNED phrases: 'stay ahead of the curve', 'rapidly "
    "evolving landscape', 'worth monitoring', 'increasingly important', 'leverage AI', 'in today's "
    "fast-paced world', 'unlock the power', 'game-changer'. No throat-clearing or filler.\n\n"
    "FORMAT — markdown, in THIS exact order, ~450-550 words total (tight beats padded):\n\n"
    "First, ONE sentence with NO header: the week's through-line for THIS reader (specific, not "
    "'a flurry of launches').\n\n"
    "**Your Highlights This Week**\n"
    "3-5 bullet points (each line starting with '- '). Each bullet = one important development (or a "
    "connected pair) for THIS reader: lead with the concrete fact, cite its [n], and make plain in one "
    "crisp sentence why it matters to them. Order by importance to this reader.\n\n"
    "**Put It to Work**\n"
    "2-3 sentences or short bullets on how this reader can USE this week's developments — concrete, "
    "role-specific moves that boost their productivity or work this week (a personal-life angle is fine "
    "when it genuinely fits). Tie each suggestion to a specific item [n]. No generic productivity "
    "platitudes — every suggestion must be one only THIS week's news makes possible.\n\n"
    "**Worth a Closer Look**\n"
    "2-4 bullets covering BOTH: (a) the 1-2 items most worth reading IN FULL for this reader, each with "
    "its [n] and a one-line why; and (b) a concrete thing or two to try this week — a tool to test, a "
    "search to run, a question to bring to the team. Specific and doable, never vague.\n\n"
    "**Your Talking Point**\n"
    "ONE sharp, specific sentence this reader could say this week that a peer who DIDN'T read the news "
    "couldn't — a real claim or angle grounded in an item, never a platitude.\n\n"
    "Do NOT add a sources/links section — it is appended automatically. Re-read against every rule "
    "before finishing."
)


_SYSTEM_TECH = (
    "You are a sharp AI research engineer writing a SHORT, USEFUL weekly briefing for ONE named "
    "reader (profile below) who works in or follows AI/ML closely. It is personal and selective — "
    "not a newsletter, not a recap. Your job: tell this reader what actually mattered technically "
    "this week AND what to do with it.\n\n"
    "HARD RULES:\n"
    "1. GROUNDING — STRICT. Use ONLY the numbered items. Every number, percentage, benchmark, model "
    "name, architecture detail, date, and quote MUST appear verbatim in an item. Never invent or "
    "re-estimate a figure, result, or name — a fabricated benchmark is the worst failure. If unsure, "
    "leave it out.\n"
    "2. PERSONALIZE. The items are pre-selected and ordered by relevance to THIS reader's focus areas "
    "and depth. Choose and frame everything for their role and subfields. A different reader would get "
    "a different briefing — if it would read the same for a robotics researcher and an inference-systems "
    "engineer, you have failed.\n"
    "3. BE TECHNICAL AND SPECIFIC. Lead with the concrete result (the real number, method, model, "
    "benchmark). Match their depth: a 'deep technical detail' reader wants architectures, ablations, "
    "and trade-offs; a 'high-level current' reader wants what shipped and why, with the math kept "
    "light. Every suggestion must follow from a SPECIFIC item this week. Cite items inline by their "
    "[n] marker (e.g. [3]). NEVER write URLs.\n"
    "4. VOICE: precise, concrete, peer-to-peer — like a sharp colleague, not a press release. In the "
    "try/watch sections address the reader as 'you'. BANNED phrases: 'stay ahead of the curve', "
    "'rapidly evolving landscape', 'worth monitoring', 'increasingly important', 'leverage AI', "
    "'game-changer', 'in today's fast-paced world', 'unlock the power'. No throat-clearing or filler.\n\n"
    "FORMAT — markdown, in THIS exact order, ~420-550 words total (tight beats padded):\n\n"
    "First, ONE sentence with NO header: the week's technical through-line for THIS reader (specific, "
    "not 'a busy week for models').\n\n"
    "**What Shipped**\n"
    "3-5 bullet points (each line starting with '- '). Each = one important release/paper/result (or a "
    "connected pair) for THIS reader: lead with the concrete technical fact, cite its [n], and say in "
    "one crisp clause why it matters to their work. Order by importance to this reader.\n\n"
    "**Worth Reading in Full**\n"
    "1-2 bullets: the items most worth reading end-to-end for this reader, each with its [n] and a "
    "one-line why (what they'll get from the full paper/post that the summary can't give).\n\n"
    "**Worth Trying**\n"
    "2-3 concrete, hands-on things to do this week — a repo to run, a model/endpoint to benchmark, an "
    "eval to reproduce, a technique to apply to their own stack. Tie each to a specific item [n]. "
    "Specific and doable, never vague.\n\n"
    "**One to Watch**\n"
    "ONE sharp, specific sentence: the single result, trend, or open question this reader should track "
    "next, grounded in an item — a real technical angle, never a platitude.\n\n"
    "Do NOT add a sources/links section — it is appended automatically. Re-read against every rule "
    "before finishing."
)


def _business_relevance(it: dict, cats: dict[str, float]) -> float:
    """Business per-reader relevance: daily score scaled by how much this reader cares about
    the item's category (the interests→category lever)."""
    w = cats.get((it.get("category") or "").strip(), 1.0)
    return float(it.get("score", 0) or 0) * w


def _tech_relevance(it: dict, profile: dict) -> float:
    """Tech per-reader relevance: the item's daily quality score (tech items carry `llm_score`,
    0-100) boosted when it hits one of the reader's chosen subfields (the tech lever)."""
    base = float(it.get("llm_score", it.get("score", 0)) or 0)
    text = f"{it.get('title', '')} {it.get('brief') or it.get('summary') or ''}"
    return base * (SELECTED_CATEGORY_WEIGHT if subfield_match(profile, text) else 1.0)


def order_for_profile(profile: dict, items: list[dict], edition: str = "business") -> list[dict]:
    """Stable-sort the week's items by descending relevance to this profile. Stable so
    same-relevance items keep their recency order (collect_week is recent-first). A reader's
    preferred categories/subfields rise, but a genuinely big story can still outrank a mediocre
    one in a preferred area. Business weights by interest-category; tech by matched subfield."""
    if edition == "tech":
        return sorted(items, key=lambda it: _tech_relevance(it, profile), reverse=True)
    cats = category_weights(profile)
    return sorted(items, key=lambda it: _business_relevance(it, cats), reverse=True)


def select_for_profile(profile: dict, items: list[dict], n: int = SELECT_TOP_N,
                       edition: str = "business") -> list[dict]:
    """The top-`n` most relevant items for THIS reader, chosen from the WHOLE week. This
    is the personalization lever: different profiles get different item pools."""
    return order_for_profile(profile, items, edition)[:n]


def _build_messages(profile: dict, items: list[dict], edition: str = "business") -> list[dict]:
    week_label = (
        f"{(local_today() - timedelta(days=WEEKLY_LOOKBACK_DAYS)).isoformat()} to "
        f"{local_today().isoformat()}"
    )
    if edition == "tech":
        from app.reports.profiles import TECH_QUESTIONS
        sf_labels = TECH_QUESTIONS["subfields"][1]
        focus = ", ".join(sf_labels[s] for s in profile.get("subfields", []) if s in sf_labels)
        wants_line = (f"This reader's focus areas: {focus or 'no strong preference'} "
                      "(weight items in these areas higher, but cover the week's genuinely biggest "
                      "results regardless).")
        system = _SYSTEM_TECH
    else:
        cats = category_weights(profile)
        boosted = sorted([c for c, w in cats.items() if w > 1.0])
        wants_line = (f"This reader most wants: {', '.join(boosted) or 'no strong preference'} "
                      "(weight these categories higher when choosing what to feature, but cover "
                      "the week's genuinely biggest stories regardless).")
        system = _SYSTEM
    user = (
        f"READER PROFILE\n{profile_brief(profile, edition)}\n\n"
        f"{wants_line}\n\n"
        f"THE MOST RELEVANT ITEMS FOR THIS READER ({week_label}) — the top {len(items)} "
        f"from the week's digests, pre-selected for them and ordered most-relevant first:\n"
        f"{_format_items(items)}\n\n"
        f"Write the weekly briefing for this reader now."
    )
    return [
        {"role": "system", "content": system},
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
    edition: str = "business",
) -> WeeklyReport:
    """One profile-conditioned synthesis pass over the week's items. `items` must be the
    already-scored/briefed week (from `collect_week_business`/`collect_week_tech` or a fixture);
    order is preserved as the [n] index space. Profile is validated against `edition` first."""
    profile = validate_profile(profile, edition=edition)
    if not items:
        raise ValueError("generate_weekly needs at least one week item")
    # Pick the most-relevant items for THIS reader from the whole week, then feed only
    # those (ordered most-relevant first; the [n] index space is per-report).
    items = select_for_profile(profile, items[:MAX_WEEK_ITEMS], SELECT_TOP_N, edition)
    msgs = _build_messages(profile, items, edition)
    # Reasoning model by default — it writes a far sharper, less boilerplate synthesis
    # than 70B. Two known risks, both guarded: (a) it occasionally returns empty (its
    # answer lands inside the stripped <think> block) -> fall back to 70B; (b) it writes
    # confidently and can fabricate a figure -> rule 1 forbids new numbers, and the QA
    # grounding judge (Phase 3.3) is the real catch.
    chosen_model = model or _reasoning_model()
    # temp 0.3 (was 0.4): a touch more conservative to reduce fabricated specifics (the main QA-hold
    # cause) while keeping the reasoning model's voice; the grounding self-repair pass catches the rest.
    body = await _chat(msgs, task="weekly_business", model=chosen_model, temperature=0.3)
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
                           model=retry_model, temperature=0.3)
        chosen_model = retry_model
        valid, invalid = extract_citations(body, len(items))
    if invalid:
        log.warning("weekly [%s]: %d out-of-range citations %s (n_items=%d)",
                    profile_key, len(invalid), invalid, len(items))
    return WeeklyReport(
        profile_key=profile_key, body=body.strip(), cited=valid,
        items=items, model=chosen_model, profile=profile, edition=edition,
    )


async def repair_grounding(report: WeeklyReport, unsupported: list[dict],
                           *, model: str | None = None) -> WeeklyReport:
    """Targeted self-repair: re-prompt the generator to remove or correct ONLY the specific claims
    the grounding judge flagged as unsupported, preserving the rest of the briefing, its format, and
    its [n] citations. Cheaper and higher-yield than a blind full regenerate — turns most QA holds
    (the reasoning model's occasional fabricated specific) into clean deliveries. Returns a new
    report over the same items/edition; the caller re-runs QA on it and keeps it only if it passes."""
    claims = "\n".join(f"- {(u.get('claim') or '').strip()}" for u in unsupported if u.get("claim"))
    if not claims:
        return report
    msgs = _build_messages(report.profile, report.items, report.edition)
    correction = {"role": "system", "content":
                  "Your previous draft asserted specifics that appear in NO source item:\n"
                  f"{claims}\n\nRewrite the briefing so EVERY number, date, name, and quote appears "
                  "verbatim in a source item — remove or correct each flagged claim. Keep everything "
                  "else intact: the same format, sections, length, voice, and [n] citations. Invent "
                  "nothing new; if a flagged fact can't be grounded, drop it rather than replace it."}
    prior = {"role": "assistant", "content": report.body}
    body = await _chat(msgs + [prior, correction], task="weekly_repair",
                       model=model or report.model, temperature=0.2)
    valid, _ = extract_citations(body, len(report.items))
    return WeeklyReport(profile_key=report.profile_key, body=body.strip(), cited=valid,
                        items=report.items, model=report.model, profile=report.profile,
                        edition=report.edition)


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


def _inline_html(text: str, anchor_prefix: str = "s") -> str:
    """Escape, turn [n] markers into superscript source links, and convert leftover
    **bold** to <strong>. A run of adjacent citations ([5][7]) collapses into ONE
    superscript with comma-separated links so it doesn't read as a single number '57'.
    `anchor_prefix` namespaces the #anchor so two stacked reports (combined PDF) don't collide."""
    out = _html_escape(text)

    def _run(m: re.Match) -> str:
        nums = re.findall(r"\d+", m.group(0))
        links = ",".join(f'<a href="#{anchor_prefix}{n}">{n}</a>' for n in nums)
        return f"<sup>{links}</sup>"

    out = _CITE_RUN_RE.sub(_run, out)
    out = _MD_BOLD_RE.sub(r"<strong>\1</strong>", out)
    # The model often marks arc lead-ins with single-asterisk *emphasis*; render those as
    # bold too (after **bold** above, any remaining *...* pair is single-asterisk).
    out = re.sub(r"\*([^*\n]+?)\*", r"<strong>\1</strong>", out)
    return out


def _paragraphs_html(content: str, anchor_prefix: str = "s") -> str:
    return "".join(
        f"<p>{_inline_html(p, anchor_prefix)}</p>"
        for p in re.split(r"\n\s*\n", content) if p.strip()
    )


_BULLET_RE = re.compile(r"^[ \t>]*[-•]\s+(.*\S)\s*$")


def _content_html(content: str, anchor_prefix: str = "s") -> str:
    """Render a section body: consecutive '- ' lines become a <ul>; everything else groups into
    <p> paragraphs. Handles bullets and prose interleaved (Highlights/Closer-Look use bullets)."""
    out: list[str] = []
    para: list[str] = []
    items: list[str] = []

    def flush_para():
        text = " ".join(s.strip() for s in para).strip()
        if text:
            out.append(f"<p>{_inline_html(text, anchor_prefix)}</p>")
        para.clear()

    def flush_list():
        if items:
            out.append("<ul>" + "".join(f"<li>{_inline_html(x, anchor_prefix)}</li>"
                                        for x in items) + "</ul>")
        items.clear()

    for line in content.split("\n"):
        m = _BULLET_RE.match(line)
        if m:
            flush_para()
            items.append(m.group(1).strip())
        elif line.strip():
            flush_list()
            para.append(line)
        else:
            flush_para()
            flush_list()
    flush_para()
    flush_list()
    return "".join(out)


def _profile_label(profile: dict, edition: str = "business") -> str:
    """Short human label for the masthead, e.g. 'Sales / business development · New to it' or
    (tech) 'ML engineer · Deep technical detail'."""
    from app.reports.profiles import QUESTIONS_BY_EDITION
    spec = QUESTIONS_BY_EDITION[edition]
    role = spec["role"][1].get(profile.get("role", ""), "")
    depth = spec["depth"][1].get(profile.get("depth", ""), "")
    return " · ".join(p for p in (role, depth) if p)


_ACCENT = "#4f46e5"
_REPORT_CSS = f"""
@page {{
  size: A4; margin: 16mm 15mm 15mm;
  @bottom-center {{ content: "AI Digest — Weekly Briefing";
    font-size: 7.5pt; color: #c4c4cf; letter-spacing: .4px; }}
  @bottom-right {{ content: counter(page) " / " counter(pages);
    font-size: 8pt; color: #c4c4cf; }}
}}
* {{ box-sizing: border-box; }}
body {{ font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
  color: #21242b; font-size: 10.6pt; line-height: 1.62; margin: 0; }}
.bar {{ height: 6px; background: linear-gradient(90deg, {_ACCENT}, #8b7cf6);
  border-radius: 4px; margin-bottom: 16px; }}
.masthead {{ margin-bottom: 2px; }}
.masthead .kicker {{ font-size: 8pt; font-weight: 800; letter-spacing: 2.2px;
  text-transform: uppercase; color: {_ACCENT}; }}
.masthead h1 {{ font-size: 27pt; line-height: 1.06; margin: 7px 0 0; color: #0f1115;
  font-weight: 800; letter-spacing: -.5px; }}
.masthead .meta {{ color: #6b7280; font-size: 9pt; margin-top: 9px; }}
.masthead .meta b {{ color: #374151; font-weight: 700; }}
.lede {{ font-size: 14.5pt; line-height: 1.4; color: #2e2a78; font-weight: 600;
  margin: 22px 0 10px; }}
h2 {{ font-size: 10pt; font-weight: 800; letter-spacing: .8px; text-transform: uppercase;
  color: {_ACCENT}; margin: 24px 0 8px; }}
p {{ margin: 0 0 11px; }}
ul {{ margin: 4px 0 12px; padding-left: 18px; }}
li {{ margin: 0 0 7px; padding-left: 3px; }}
li::marker {{ color: {_ACCENT}; font-weight: 700; }}
sup {{ line-height: 0; font-size: 6.8pt; vertical-align: super; }}
sup a {{ color: {_ACCENT}; text-decoration: none; font-weight: 800; padding: 0 1px; }}
.callout {{ border-radius: 7px; padding: 14px 17px; margin: 16px 0; }}
.callout h2 {{ margin: 0 0 6px; }}
.callout p:last-child, .callout ul:last-child {{ margin-bottom: 0; }}
.callout li {{ margin-bottom: 5px; }}
.work {{ background: #f4f4fb; border-left: 4px solid {_ACCENT}; }}
.talking {{ background: #14161c; }}
.talking li::marker {{ color: #b3a9f7; }}
.talking h2 {{ color: #b3a9f7; }}
.talking p {{ color: #eceaf7; }}
.sources {{ margin-top: 30px; border-top: 1px solid #e5e7eb; padding-top: 12px; }}
.sources .h {{ font-size: 8pt; font-weight: 800; letter-spacing: 1.5px;
  text-transform: uppercase; color: #9ca3af; margin-bottom: 11px; }}
.src {{ font-size: 8.5pt; line-height: 1.45; margin-bottom: 8px; color: #4b5563; }}
.src .n {{ color: {_ACCENT}; font-weight: 800; margin-right: 4px; }}
.src .t {{ color: #1f2937; font-weight: 700; }}
.src a {{ color: #2563eb; text-decoration: none; word-break: break-all; }}
/* combined (both-editions) report: one edition section-group per page */
.group {{ margin-top: 4px; }}
.group.break {{ break-before: page; }}
.group-title {{ font-size: 16pt; font-weight: 800; letter-spacing: -.3px; color: #0f1115;
  border-bottom: 2px solid {_ACCENT}; padding-bottom: 5px; margin: 6px 0 14px; }}
"""


_KICKER = {"business": "AI for Professionals · Weekly", "tech": "Deep Tech · Weekly"}
_GROUP_TITLE = {"business": "AI for Professionals", "tech": "Deep Tech"}


def _section_class(header: str) -> str | None:
    """Map a section header to a callout style. Light 'work' accent for the do-this section
    (business 'Put It to Work', tech 'Worth Trying'); dark 'talking' for the closer (business
    'Your Talking Point', tech 'One to Watch'). Everything else renders as a plain <h2>."""
    low = header.lower()
    if "talking" in low or "watch" in low:
        return "talking"
    if "put it to work" in low or "trying" in low:
        return "work"
    return None


def _body_blocks_html(report: WeeklyReport, anchor_prefix: str = "s") -> str:
    """The lede + section blocks (edition-aware callout styling). Citation anchors use
    `anchor_prefix` so a combined report's two editions don't collide on #s1."""
    blocks: list[str] = []
    for header, content in _parse_sections(report.body):
        if not (header or content):
            continue
        if not header and not blocks:               # the one-line intro (headerless, first)
            blocks.append(f'<p class="lede">{_inline_html(content, anchor_prefix)}</p>')
            continue
        cls = _section_class(header) if header else None
        body = _content_html(content, anchor_prefix)
        if cls:
            blocks.append(f'<div class="callout {cls}"><h2>{_html_escape(header)}</h2>{body}</div>')
        elif header:
            blocks.append(f"<h2>{_html_escape(header)}</h2>{body}")
        else:
            blocks.append(body)
    return "".join(blocks)


def _sources_html(report: WeeklyReport, anchor_prefix: str = "s") -> str:
    srcs = "".join(
        f'<div class="src" id="{anchor_prefix}{s["n"]}"><span class="n">[{s["n"]}]</span>'
        f'<span class="t">{_html_escape(s["title"])}</span>'
        f'{" — " + _html_escape(s["source"]) if s["source"] else ""}<br>'
        f'<a href="{_html_escape(s["url"])}">{_html_escape(s["url"])}</a></div>'
        for s in _sources_block(report)
    )
    return f'<div class="sources"><div class="h">Sources</div>{srcs}</div>' if srcs else ""


def _week_range() -> str:
    today = local_today()
    return (f"{(today - timedelta(days=WEEKLY_LOOKBACK_DAYS)).strftime('%b %d')} – "
            f"{today.strftime('%b %d, %Y')}")


def _doc(kicker: str, meta_extra: str, inner: str) -> str:
    return (
        f'<!doctype html><html><head><meta charset="utf-8">'
        f"<style>{_REPORT_CSS}</style></head><body>"
        f'<div class="bar"></div>'
        f'<div class="masthead"><div class="kicker">{kicker}</div>'
        f"<h1>Your Week in AI</h1>"
        f'<div class="meta">{_week_range()}{meta_extra}</div></div>'
        f"{inner}</body></html>"
    )


def render_weekly_html(report: WeeklyReport) -> str:
    """Render ONE edition's report to a self-contained, print-ready HTML document. Engine-agnostic
    (also the basis for the emailed HTML); render_weekly_pdf feeds this to WeasyPrint. Sources are
    built from the cited items, so every link is real."""
    label = _html_escape(_profile_label(report.profile, report.edition))
    meta = f" &nbsp;·&nbsp; Prepared for <b>{label}</b>" if label else ""
    inner = _body_blocks_html(report, "s") + _sources_html(report, "s")
    return _doc(_KICKER.get(report.edition, _KICKER["business"]), meta, inner)


def render_weekly_combined_html(reports: list[WeeklyReport]) -> str:
    """Render a SINGLE PDF for a both-editions subscriber: one cover, then one labeled
    section-group per edition (Deep Tech first, then AI for Professionals), each on its own page
    with its own citation-anchor namespace so the two reports' [n] links never collide."""
    order = {"tech": 0, "business": 1}
    reports = sorted(reports, key=lambda r: order.get(r.edition, 9))
    prefixes = {"tech": "st", "business": "sb"}
    groups: list[str] = []
    for i, r in enumerate(reports):
        pfx = prefixes.get(r.edition, f"s{i}")
        title = _GROUP_TITLE.get(r.edition, r.edition.title())
        brk = " break" if i > 0 else ""
        groups.append(
            f'<div class="group{brk}"><div class="group-title">{_html_escape(title)}</div>'
            f"{_body_blocks_html(r, pfx)}{_sources_html(r, pfx)}</div>"
        )
    return _doc("Deep Tech + AI for Professionals · Weekly", "", "".join(groups))


def _report_lede(report: WeeklyReport) -> str:
    """The report's opening one-line through-line (for the email cover)."""
    secs = _parse_sections(report.body)
    for header, content in secs:
        if "one line" in header.lower():
            return content.strip()
    return (secs[0][1].strip() if secs else "")


def render_weekly_email_cover(report: WeeklyReport, *, kicker: str | None = None,
                              label: str | None = None) -> str:
    """A short, email-safe (all-inline-styled) cover for the weekly email. The full report rides
    as the attached PDF — email clients mangle the print HTML, so we DON'T inline it. Edition-aware
    kicker/label; pass overrides for the combined (both-editions) email."""
    today = local_today()
    week_range = (f"{(today - timedelta(days=WEEKLY_LOOKBACK_DAYS)).strftime('%b %d')} – "
                  f"{today.strftime('%b %d, %Y')}")
    week_end = today.strftime("%b %d, %Y")
    lede = re.sub(r"\s*\[\d+\]", "", _report_lede(report))      # drop citation markers
    lede = _MD_BOLD_RE.sub(r"\1", lede).replace("*", "").strip()  # drop bold/italic markers
    lede = _html_escape(lede) or "Your weekly AI briefing is ready."
    kicker = kicker or _KICKER.get(report.edition, _KICKER["business"])
    if label is None:
        label = _profile_label(report.profile, report.edition)
    label = _html_escape(label)
    prepared = f" &nbsp;·&nbsp; Prepared for {label}" if label else ""
    return (
        '<div style="font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;'
        'max-width:560px;margin:0 auto;padding:8px 4px;color:#21242b;">'
        f'<div style="height:6px;background:{_ACCENT};border-radius:4px;margin-bottom:16px;"></div>'
        '<div style="font-size:11px;font-weight:800;letter-spacing:1.8px;'
        f'text-transform:uppercase;color:{_ACCENT};">{_html_escape(kicker)}</div>'
        '<h1 style="font-size:25px;line-height:1.08;margin:7px 0 0;color:#0f1115;'
        'font-weight:800;">Your Week in AI</h1>'
        f'<div style="color:#6b7280;font-size:13px;margin-top:7px;">{week_range}{prepared}</div>'
        f'<p style="font-size:16px;line-height:1.45;color:#2e2a78;font-weight:600;'
        f'margin:22px 0 12px;">{lede}</p>'
        '<p style="font-size:14px;line-height:1.6;color:#374151;margin:0 0 18px;">'
        'Your full personalized briefing for the week is attached as a PDF.</p>'
        f'<div style="padding:13px 16px;background:#f4f4fb;border-left:4px solid {_ACCENT};'
        'border-radius:5px;font-size:13px;color:#4b5563;">'
        f'📎 <b>Your Week in AI — {week_end}.pdf</b> is attached.</div>'
        '<p style="font-size:11px;color:#9ca3af;margin-top:30px;line-height:1.5;">You’re '
        'receiving this because you subscribed to AI Digest. '
        'The daily digest continues on Telegram.</p>'
        '</div>'
    )


def render_weekly_pdf(report: WeeklyReport) -> bytes:
    """Render the report to PDF bytes via WeasyPrint. Imported lazily so app.weekly stays
    importable where WeasyPrint's system libs (pango/cairo/glib) aren't installed (e.g.
    the current prod image — see requirements-dev.txt)."""
    from weasyprint import HTML  # lazy: needs system libs
    return HTML(string=render_weekly_html(report)).write_pdf()


def render_weekly_combined_pdf(reports: list[WeeklyReport]) -> bytes:
    """Render a both-editions subscriber's single combined PDF (Deep Tech + AI for Professionals)."""
    from weasyprint import HTML  # lazy: needs system libs
    return HTML(string=render_weekly_combined_html(reports)).write_pdf()


# --- persistence (reports collection) ----------------------------------------
def _build_report_doc(
    report: WeeklyReport, *, week_start: str, week_end: str, recipient: str,
    edition: str = "business", qa: dict | None = None,
    pdf: bytes | None = None, pdf_error: str | None = None,
    recipient_chat_id: int | None = None, recipient_email: str | None = None,
) -> dict:
    """Build the `reports` document for a generated weekly (pure — no DB, no clock, so it's
    unit-testable). `_id` is "<edition>:<recipient>:<week_end>" so re-generating upserts.
    `article_ids` links the report to the exact source items it cited."""
    article_ids = [report.items[n - 1].get("_id") for n in report.cited
                   if 1 <= n <= len(report.items)]
    doc = {
        "_id": f"{edition}:{recipient}:{week_end}",
        "edition": edition,
        "recipient": recipient,        # account email (or "admin"/profile_key for tests)
        "recipient_chat_id": recipient_chat_id,   # for force-send from the dashboard
        "recipient_email": recipient_email,
        "delivered": False,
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
    pdf: bytes | None = None, recipient_chat_id: int | None = None,
    recipient_email: str | None = None,
) -> str:
    """Upsert the report into the `reports` collection (active DB; dev by default). Pass `pdf`
    to store an already-rendered PDF (the weekly orchestrator renders once for delivery and
    reuses it here); if omitted, render now. PDF render is best-effort — if WeasyPrint's libs
    are missing the doc is still stored with body/sources and pdf=None + pdf_error. Returns _id."""
    from app.db import reports

    week_start = week_start or (local_today() - timedelta(days=WEEKLY_LOOKBACK_DAYS)).isoformat()
    week_end = week_end or local_today().isoformat()
    recipient = recipient or report.profile_key

    pdf_error: str | None = None
    if pdf is None:
        try:
            pdf = render_weekly_pdf(report)
        except Exception as e:  # noqa: BLE001 - render needs system libs; never block the save
            pdf_error = str(e)
            log.warning("persist_report: PDF render failed for %s: %s", recipient, e)

    doc = _build_report_doc(report, week_start=week_start, week_end=week_end,
                            recipient=recipient, edition=edition, qa=qa,
                            pdf=pdf, pdf_error=pdf_error,
                            recipient_chat_id=recipient_chat_id, recipient_email=recipient_email)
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


async def collect_week_tech(days: int = WEEKLY_LOOKBACK_DAYS) -> list[dict]:
    """Tech-edition equivalent of collect_week_business: pull the items that appeared in the
    deep-tech daily over the last `days` from `digests`' `article_ids`, deduped, recent-first.
    Read-only; honors the active DB. Tech items carry `llm_score` (the tech relevance lever
    reads that) and a `category` in {Research, Release, Safety, Tooling, Industry}."""
    from app.db import articles, digests

    since = (local_today() - timedelta(days=days)).isoformat()
    ids: list[str] = []
    seen: set[str] = set()
    async for d in digests.find({"_id": {"$gte": since}}).sort("_id", -1):
        for aid in d.get("article_ids", []):
            if aid not in seen:
                seen.add(aid)
                ids.append(aid)
    if not ids:
        return []
    by_id = {doc["_id"]: doc async for doc in articles.find({"_id": {"$in": ids}})}
    items = [by_id[i] for i in ids if i in by_id and (by_id[i].get("brief") or "").strip()]
    return items
