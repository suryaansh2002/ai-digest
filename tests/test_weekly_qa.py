"""Hermetic tests for the weekly QA harness (Phase 3.3). Pure logic only — the LLM judges
(grounding/rubric) hit Groq and are validated by the live QA run, not here. We do test the
JSON-parsing helper and that the judges fail-closed on bad input."""
import asyncio

from app.reports.weekly import WeeklyReport, extract_citations
from app.reports.weekly_qa import (
    GOLDEN_WEEK,
    _banned_hits,
    _parse_json,
    content_checks,
    swap_verdict,
)


def _report(body, n_items, key="x", profile=None):
    items = [{"_id": f"i{i}", "url": f"https://e/{i}", "title": f"Item {i}", "source": "S",
              "brief": "b", "category": "Launch", "score": 7} for i in range(1, n_items + 1)]
    cited, _ = extract_citations(body, n_items)
    return WeeklyReport(profile_key=key, body=body, cited=cited, items=items,
                        model="m", profile=profile or {})


# --- content checks ----------------------------------------------------------
def _long(words, tail="[1]"):
    return ("w " * words).strip() + " " + tail


def test_content_checks_pass_on_clean_report():
    r = _report(_long(300), 2)
    c = content_checks(r)
    assert c["ok"] and not c["issues"]


def test_content_checks_flags_too_short():
    c = content_checks(_report("short [1]", 1))
    assert not c["ok"] and any("too short" in i for i in c["issues"])


def test_content_checks_flags_banned_phrases():
    r = _report(_long(300) + " it's essential to stay informed and stay ahead of the curve", 1)
    c = content_checks(r)
    assert not c["ok"]
    assert "it's essential to stay informed" in c["banned"]
    assert "stay ahead of the curve" in c["banned"]


def test_content_checks_flags_invalid_citation():
    c = content_checks(_report(_long(300, tail="[9]"), 2))  # [9] out of range
    assert not c["ok"] and any("citations" in i for i in c["issues"])


def test_content_checks_flags_bad_source_url():
    r = _report(_long(300), 1)
    r.items[0]["url"] = "not-a-url"
    c = content_checks(r)
    assert not c["ok"] and any("no valid URL" in i for i in c["issues"])


def test_banned_hits_is_case_insensitive():
    assert "worth monitoring" in _banned_hits("This is Worth Monitoring closely")


# --- swap gate ---------------------------------------------------------------
def test_swap_verdict_passes_when_pools_differ():
    a = _report("[1][2][3]", 6, "a")
    b = _report("[4][5][6]", 6, "b")  # disjoint item ids -> overlap 0
    v = swap_verdict({"a": a, "b": b})
    assert v["ok"] and v["mean_overlap"] == 0.0


def test_swap_verdict_fails_when_pools_identical():
    a = _report("[1][2][3]", 6, "a")
    b = _report("[1][2][3]", 6, "b")  # identical -> overlap 1.0
    v = swap_verdict({"a": a, "b": b})
    assert not v["ok"] and v["max_overlap"] == 1.0


def test_swap_verdict_skipped_with_one_report():
    assert swap_verdict({"only": _report("[1]", 1)})["ok"] is None


# --- json parsing ------------------------------------------------------------
def test_parse_json_plain():
    assert _parse_json('{"verdict": "pass"}')["verdict"] == "pass"


def test_parse_json_strips_code_fence():
    assert _parse_json('```json\n{"ok": true}\n```')["ok"] is True


# --- golden set fixture integrity --------------------------------------------
def test_golden_week_items_well_formed():
    assert len(GOLDEN_WEEK) >= 6
    cats = set()
    for it in GOLDEN_WEEK:
        assert it["url"].startswith("https://")
        assert it["brief"] and it["title"] and 0 <= it["score"] <= 10
        cats.add(it["category"])
    assert len(cats) >= 4  # spans enough categories to exercise personalization
