"""QA harness for the weekly report (Phase 3.3 / NEXT_STEPS §10).

Layers, cheapest → most-expensive:
  1. content_checks  — pure/deterministic: length, citations resolve, source links valid,
     no banned filler phrases. No network.
  2. swap_verdict    — personalization gate: contrasting profiles must feature different
     items (built on weekly.featured_overlap, §10.3). Pure.
  3. grounding_judge — LLM fact-checker: every specific claim (number/date/name/quote) must
     trace to a source item. THIS is the catch that structural verify_citations can't make
     (e.g. a fabricated "$150B" or a rounded "$1T") — §10.1.
  4. rubric_judge    — LLM editor scoring groundedness/specificity/personalization/voice/
     completeness 1-5, with a pass/hold gate — §10.2.
  5. judge_report    — runs all of the above and returns one pass/hold verdict for the report.

The judges use the DEFAULT model (llama-70b) with JSON mode — deliberately a DIFFERENT model
from the gpt-oss-120b generator, so the check is independent of the writer. On any judge/parse
error we return a FAIL/hold (never silently pass).

run_golden_set() re-runs a fixed synthetic week × profiles through judge_report so a prompt or
code change can't silently degrade quality (§10.4).
"""
from __future__ import annotations

import itertools
import json
import logging
import re

from app.config import settings
from app.pipeline import _chat
from app.profiles import profile_brief
from app.weekly import (
    WeeklyReport,
    _sources_block,
    featured_overlap,
    generate_weekly,
    verify_citations,
)

log = logging.getLogger(__name__)

# Filler/hedge phrases the weekly must never contain (mirrors the generator's banned list,
# enforced here as an objective gate rather than trusting the prompt).
BANNED_PHRASES = [
    "it's essential to stay informed",
    "stay ahead of the curve",
    "rapidly evolving landscape",
    "will likely have significant implications",
    "worth monitoring",
    "increasingly important",
    "in today's fast-paced",
    "navigate the complexities",
    "ever-changing",
]

WORD_MIN = 250
WORD_MAX = 800
SWAP_MAX_MEAN_OVERLAP = 0.5  # mean featured-overlap across contrasting profiles must be ≤ this


# --- 1. deterministic content / render checks (pure) -------------------------
def _banned_hits(body: str) -> list[str]:
    low = body.lower()
    return [p for p in BANNED_PHRASES if p in low]


def content_checks(report: WeeklyReport) -> dict:
    """Objective, network-free gate: length, citations resolve to real items, every source
    link is a real URL, and no banned filler phrases. `ok` False holds the report."""
    issues: list[str] = []
    wc = len(report.body.split())
    if wc < WORD_MIN:
        issues.append(f"too short ({wc} words < {WORD_MIN})")
    if wc > WORD_MAX:
        issues.append(f"too long ({wc} words > {WORD_MAX})")

    cv = verify_citations(report)
    if not cv["ok"]:
        issues.append(f"citations: invalid={cv['invalid']} cited={cv['cited_count']}")
    for s in _sources_block(report):
        if not str(s["url"]).startswith(("http://", "https://")):
            issues.append(f"source [{s['n']}] has no valid URL")

    banned = _banned_hits(report.body)
    if banned:
        issues.append("banned phrases: " + ", ".join(banned))

    return {"ok": not issues, "word_count": wc, "banned": banned,
            "cited_count": cv["cited_count"], "issues": issues}


def pdf_render_check(report: WeeklyReport, *, min_pages: int = 1, max_pages: int = 4) -> dict:
    """Deterministic render check (§10.5): the report renders to PDF without error and within
    a sane page range. Needs WeasyPrint's system libs; returns ok=None (skipped) if absent."""
    try:
        from weasyprint import HTML  # lazy: system libs may be missing
        from app.weekly import render_weekly_html
    except Exception as e:  # noqa: BLE001 - import OR lib-load failure
        return {"ok": None, "skipped": f"weasyprint unavailable: {e}"}
    try:
        pages = len(HTML(string=render_weekly_html(report)).render().pages)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}
    return {"ok": min_pages <= pages <= max_pages, "pages": pages}


# --- 2. swap-test gate (pure) ------------------------------------------------
def swap_verdict(reports: dict[str, WeeklyReport],
                 max_mean_overlap: float = SWAP_MAX_MEAN_OVERLAP) -> dict:
    """Personalization gate over reports for ≥2 contrasting profiles. Reports the pairwise
    featured-overlap, its mean and max; `ok` keys off the MEAN (a single high-overlap pair can
    be legitimate when two profiles genuinely share an interest in a lopsided week)."""
    keys = list(reports)
    if len(keys) < 2:
        return {"ok": None, "skipped": "need ≥2 reports", "pairwise": {}}
    pairwise = {f"{a}|{b}": featured_overlap(reports[a], reports[b])
                for a, b in itertools.combinations(keys, 2)}
    vals = list(pairwise.values())
    mean = round(sum(vals) / len(vals), 2)
    return {"ok": mean <= max_mean_overlap, "mean_overlap": mean,
            "max_overlap": max(vals), "pairwise": pairwise}


# --- 3 & 4. LLM judges -------------------------------------------------------
def _parse_json(text: str) -> dict:
    t = (text or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", t).strip()
    return json.loads(t)


def _items_block(report: WeeklyReport) -> str:
    lines = []
    for n, it in enumerate(report.items, 1):
        brief = (it.get("brief") or it.get("summary") or "").strip()
        pub = it.get("published")
        ds = pub.strftime("%b %d, %Y") if hasattr(pub, "strftime") else ""
        head = f"[{n}] {(it.get('title') or '').strip()} — {it.get('source', '?')}"
        if ds:
            head += f" ({ds})"
        lines.append(f"{head}\n    {brief}")
    return "\n".join(lines)


_GROUNDING_SYS = (
    "You are a strict fact-checker for a weekly AI briefing. You are given the numbered SOURCE "
    "items (with dates) the briefing was written from, then the briefing.\n\n"
    "A briefing legitimately mixes TWO kinds of statements:\n"
    "  (A) FACTUAL ASSERTIONS — specific numbers, percentages, dollar amounts, dates, counts, "
    "named products/people, events, or quotes, stated as things that are true.\n"
    "  (B) ANALYSIS — the analyst's interpretation, predictions, implications, and advice "
    "('this means…', 'likely to…', 'you should…', 'could…', 'positioning X gives you…').\n\n"
    "Flag ONLY type-(A) assertions NOT supported by any source item: a number/date/name/quote/"
    "event that appears in NO item, or a figure changed into a DIFFERENT specific value. "
    "Do NOT flag type-(B) statements — predictions, recommendations, and 'so what' framing are "
    "the analyst's job and need no source, EXCEPT when they embed a fabricated specific (e.g. a "
    "made-up date like 'filed in the next 12 weeks', or an invented dollar figure). Faithful "
    "paraphrase and clearly-approximate rounding ('nearly $1T' for $965B) are fine.\n\n"
    'Return ONLY JSON: {"unsupported": [{"claim": "...", "reason": "..."}], '
    '"verdict": "pass" | "fail"}. verdict is "fail" only if `unsupported` is non-empty.'
)


async def grounding_judge(report: WeeklyReport, *, model: str | None = None) -> dict:
    """LLM fact-check: are all the briefing's specific claims supported by its source items?
    Independent model (default llama-70b, JSON mode). On error returns a FAIL (never passes
    silently)."""
    msgs = [
        {"role": "system", "content": _GROUNDING_SYS},
        {"role": "user", "content": f"SOURCE ITEMS:\n{_items_block(report)}\n\n"
                                     f"BRIEFING:\n{report.body}"},
    ]
    try:
        raw = await _chat(msgs, task="weekly_grounding_judge",
                          model=model or settings.groq_model,
                          response_format={"type": "json_object"}, temperature=0)
        data = _parse_json(raw)
        unsupported = data.get("unsupported") or []
        return {"ok": not unsupported, "unsupported": unsupported,
                "verdict": data.get("verdict", "fail" if unsupported else "pass")}
    except Exception as e:  # noqa: BLE001
        log.warning("grounding_judge failed: %s", e)
        return {"ok": False, "unsupported": [], "verdict": "fail", "error": str(e)}


_RUBRIC_DIMS = ["groundedness", "specificity", "personalization_fit", "voice", "completeness"]
_RUBRIC_SYS = (
    "You are a demanding editor grading a PERSONALIZED weekly AI briefing written for one reader "
    "(profile given). By design the briefing has a one-line intro, then sections: 'Your Highlights "
    "This Week' (bullets), 'Put It to Work' (direct, actionable advice to the reader), 'Worth a "
    "Closer Look' (what to read in full + things to try), and 'Your Talking Point'. This bulleted, "
    "second-person, advice-giving format is INTENDED — do not penalize bullets or 'you' advice as "
    "listicle or boilerplate.\n"
    "Score each dimension 1-5 (5 = excellent):\n"
    "- groundedness: claims trace to the source items; no invented or distorted specifics\n"
    "- specificity: concrete and THIS-week-specific; advice follows from real items, not generic tips\n"
    "- personalization_fit: item choice and framing fit THIS reader's role/goals/fluency\n"
    "- voice: sharp, confident advisor; direct and concrete; penalize only generic filler and hype\n"
    "- completeness: covers the week's most important items for THIS reader and is genuinely useful\n"
    'Return ONLY JSON: {"scores": {dim: int}, "notes": {dim: "one phrase"}, '
    '"overall_pass": bool}. overall_pass is true ONLY if groundedness>=4 and no dimension <3.'
)


async def rubric_judge(report: WeeklyReport, *, model: str | None = None) -> dict:
    """LLM editorial scoring across 5 dimensions with a pass/hold gate. On error returns a
    hold (overall_pass False)."""
    msgs = [
        {"role": "system", "content": _RUBRIC_SYS},
        {"role": "user", "content": f"READER PROFILE\n{profile_brief(report.profile)}\n\n"
                                     f"SOURCE ITEMS:\n{_items_block(report)}\n\n"
                                     f"BRIEFING:\n{report.body}"},
    ]
    try:
        raw = await _chat(msgs, task="weekly_rubric_judge",
                          model=model or settings.groq_model,
                          response_format={"type": "json_object"}, temperature=0)
        data = _parse_json(raw)
        scores = {d: int(data.get("scores", {}).get(d, 0)) for d in _RUBRIC_DIMS}
        gate = scores["groundedness"] >= 4 and all(v >= 3 for v in scores.values())
        return {"ok": bool(data.get("overall_pass", gate)) and gate,
                "scores": scores, "notes": data.get("notes", {})}
    except Exception as e:  # noqa: BLE001
        log.warning("rubric_judge failed: %s", e)
        return {"ok": False, "scores": {}, "notes": {}, "error": str(e)}


async def judge_report(report: WeeklyReport, *, model: str | None = None) -> dict:
    """Run all per-report gates and combine into one pass/hold verdict. `passed` requires the
    deterministic checks, the grounding judge, and the rubric gate to ALL pass; otherwise the
    report is held for human review."""
    content = content_checks(report)
    grounding = await grounding_judge(report, model=model)
    rubric = await rubric_judge(report, model=model)
    passed = bool(content["ok"] and grounding["ok"] and rubric["ok"])
    return {"profile_key": report.profile_key, "passed": passed,
            "content": content, "grounding": grounding, "rubric": rubric}


# --- 5. golden-set regression (§10.4) ----------------------------------------
# A FIXED synthetic week. Re-running these through generate_weekly + judge_report after any
# prompt/code change surfaces silent quality regressions. Items mimic real article shape
# (title/source/brief/category/score) so the judges behave as they would on live data.
GOLDEN_WEEK: list[dict] = [
    {"_id": "g1", "url": "https://example.com/openai-agent", "source": "TechCrunch AI",
     "category": "Launch", "score": 9,
     "title": "OpenAI launches Operator, an agent that books and buys on your behalf",
     "brief": "OpenAI released Operator, a consumer agent that navigates websites to complete "
              "tasks like booking travel and ordering groceries, available to Pro users at $200/mo."},
    {"_id": "g2", "url": "https://example.com/anthropic-enterprise", "source": "The Decoder",
     "category": "Adoption", "score": 8,
     "title": "Anthropic says 300 enterprises now run Claude in production",
     "brief": "Anthropic reported 300 enterprise customers using Claude in production, with "
              "Deloitte and BMW citing 40% faster document workflows."},
    {"_id": "g3", "url": "https://example.com/eu-ai-act", "source": "The Guardian AI",
     "category": "Policy", "score": 8,
     "title": "EU AI Act enforcement begins for general-purpose models",
     "brief": "The EU began enforcing AI Act obligations for general-purpose AI models, requiring "
              "transparency reports and copyright disclosures; fines reach up to 7% of revenue."},
    {"_id": "g4", "url": "https://example.com/nvidia-earnings", "source": "Ars Technica AI",
     "category": "Industry", "score": 7,
     "title": "Nvidia data-center revenue hits $41B as AI demand holds",
     "brief": "Nvidia reported $41 billion in quarterly data-center revenue, up 28% year over "
              "year, and guided higher on sustained AI training and inference demand."},
    {"_id": "g5", "url": "https://example.com/copilot-excel", "source": "The Verge",
     "category": "Productivity", "score": 7,
     "title": "Microsoft Copilot gains agentic Excel automations",
     "brief": "Microsoft added agent features to Copilot in Excel that build multi-step financial "
              "models from a prompt, rolling out to Microsoft 365 business subscribers."},
    {"_id": "g6", "url": "https://example.com/mistral-le-chat", "source": "Mistral",
     "category": "Launch", "score": 7,
     "title": "Mistral ships Le Chat Enterprise with on-prem deployment",
     "brief": "Mistral launched Le Chat Enterprise, offering self-hosted deployment and custom "
              "connectors, targeting regulated industries that can't send data to the cloud."},
    {"_id": "g7", "url": "https://example.com/ai-jobs-report", "source": "MIT Tech Review AI",
     "category": "Analysis", "score": 7,
     "title": "What the latest data says about AI and entry-level hiring",
     "brief": "An analysis of labor data finds early-career roles in support and content shrinking "
              "while AI-adjacent roles grow, urging firms to rethink junior training pipelines."},
    {"_id": "g8", "url": "https://example.com/google-tpu", "source": "The Decoder",
     "category": "Industry", "score": 6,
     "title": "Google opens its newest TPU to cloud customers",
     "brief": "Google made its latest-generation TPU available on Google Cloud, claiming 2x "
              "performance-per-dollar over the prior generation for large-model inference."},
    {"_id": "g9", "url": "https://example.com/gemini-flash", "source": "The Verge",
     "category": "Launch", "score": 8,
     "title": "Google releases Gemini 3 Flash, a low-cost long-context model",
     "brief": "Google launched Gemini 3 Flash with a 2-million-token context window at one-third "
              "the price of its Pro tier, aimed at high-volume production workloads."},
    {"_id": "g10", "url": "https://example.com/us-ai-procurement", "source": "The Guardian AI",
     "category": "Policy", "score": 7,
     "title": "US executive order sets AI procurement rules for federal agencies",
     "brief": "A new executive order requires US federal agencies to use only AI vendors that "
              "publish model cards and pass third-party bias audits, effective Q4 2026."},
    {"_id": "g11", "url": "https://example.com/jpmorgan-assistant", "source": "The Decoder",
     "category": "Adoption", "score": 8,
     "title": "JPMorgan rolls out an AI assistant to 200,000 employees",
     "brief": "JPMorgan extended its LLM Suite assistant to all 200,000 employees, reporting that "
              "analysts save an average of four hours a week on research and drafting."},
    {"_id": "g12", "url": "https://example.com/agents-state", "source": "Stratechery",
     "category": "Analysis", "score": 7,
     "title": "The state of AI agents: hype, reality, and what ships in 2026",
     "brief": "An analysis argues most 'agent' products are still scripted workflows, and that "
              "reliable multi-step autonomy remains gated by tool-use error rates above 10%."},
    {"_id": "g13", "url": "https://example.com/notion-agents", "source": "The Verge",
     "category": "Productivity", "score": 6,
     "title": "Notion adds autonomous database agents",
     "brief": "Notion launched agents that can populate, update, and cross-reference databases "
              "from a natural-language brief, available on Business and Enterprise plans."},
    {"_id": "g14", "url": "https://example.com/ai-funding-q2", "source": "Ars Technica AI",
     "category": "Industry", "score": 7,
     "title": "AI startup funding hits $58B in Q2, led by infrastructure",
     "brief": "AI startups raised $58 billion in Q2 2026, with two-thirds going to compute and "
              "infrastructure plays; application-layer rounds shrank for a second straight quarter."},
    {"_id": "g15", "url": "https://example.com/llama4", "source": "TechCrunch AI",
     "category": "Launch", "score": 8,
     "title": "Meta releases Llama 4 with native tool use",
     "brief": "Meta released Llama 4 under an open-weights license, adding native tool use and a "
              "10-million-token context window, and published benchmarks rivaling closed models."},
]


async def run_golden_set(profile_keys: list[str] | None = None, *, model: str | None = None) -> dict:
    """Generate the weekly for the golden week across the given synthetic profiles and judge each.
    Returns per-profile verdicts + the swap gate + an overall pass. Run after prompt/code changes."""
    from app.profiles import SYNTHETIC_BUSINESS_PROFILES
    keys = profile_keys or ["sales_low_fluency", "product_power_user", "founder_strategic"]
    reports: dict[str, WeeklyReport] = {}
    verdicts: dict[str, dict] = {}
    for k in keys:
        rep = await generate_weekly(SYNTHETIC_BUSINESS_PROFILES[k], GOLDEN_WEEK,
                                    profile_key=k, model=model)
        reports[k] = rep
        verdicts[k] = await judge_report(rep)
    # overall_pass keys off the per-report gates (content + grounding + rubric). Swap is
    # reported as a signal, not a hard gate here: on a fixed fixture two profiles that share a
    # top category can legitimately get overlapping pools. Swap is gated properly on a live,
    # full-size week (see swap_verdict). Note: generation is non-deterministic (temp>0), so a
    # run can occasionally fail on a fabrication the grounding judge catches — that's the
    # harness working; re-run and review rather than treating one flap as a code regression.
    swap = swap_verdict(reports)
    overall = all(v["passed"] for v in verdicts.values())
    return {"overall_pass": overall, "swap": swap, "verdicts": verdicts}
