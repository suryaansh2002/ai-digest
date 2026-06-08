"""Hermetic unit tests for the weekly-report personalization layer (Phase 3).

Pure functions only — no Groq, no DB. Covers the profile-schema contract, the
category-weight lever, and the grounding/citation + swap-test plumbing the LLM
output flows through. The generation pass itself (generate_weekly) hits Groq, so
it's validated by the admin-only live test, not here.
"""
from datetime import datetime, timezone

import pytest

from app.digest.sources import _extract_published
from app.reports.profiles import (
    EDITIONS,
    SYNTHETIC_BUSINESS_PROFILES,
    ProfileError,
    category_weights,
    profile_brief,
    questionnaire,
    subfield_match,
    validate_profile,
)
from app.reports.weekly import (
    WeeklyReport,
    _build_report_doc,
    _section_class,
    extract_citations,
    featured_overlap,
    render_weekly_combined_html,
    render_weekly_html,
    render_weekly_telegram_html,
    select_for_profile,
    verify_citations,
)


# --- scraper publish-date extraction (Mistral recency fix) -------------------
def test_extract_published_parses_article_date():
    html = "<html><body>Introducing Mistral 3 ... December 2, 2025 ...</body></html>"
    assert _extract_published(html) == datetime(2025, 12, 2, tzinfo=timezone.utc)


def test_extract_published_takes_first_date():
    html = "Published May 28, 2026. Earlier we shipped on March 16, 2026."
    assert _extract_published(html) == datetime(2026, 5, 28, tzinfo=timezone.utc)


def test_extract_published_none_when_absent():
    assert _extract_published("<html>no dates here</html>") is None
    assert _extract_published("") is None


def test_extract_published_rejects_impossible_date():
    # February 30 is invalid -> None, not a crash (recency then falls back to fetched_at)
    assert _extract_published("February 30, 2026") is None


# --- profile schema ----------------------------------------------------------
def test_all_synthetic_profiles_validate():
    for key, prof in SYNTHETIC_BUSINESS_PROFILES.items():
        validate_profile(prof), f"{key} should validate"


def test_validate_rejects_unknown_key():
    p = {**SYNTHETIC_BUSINESS_PROFILES["sales_low_fluency"], "favourite_colour": "blue"}
    with pytest.raises(ProfileError):
        validate_profile(p)


def test_validate_requires_single_select():
    p = dict(SYNTHETIC_BUSINESS_PROFILES["product_power_user"])
    del p["role"]
    with pytest.raises(ProfileError):
        validate_profile(p)


def test_validate_rejects_invalid_option():
    p = {**SYNTHETIC_BUSINESS_PROFILES["marketing_lead"], "depth": "wizard"}
    with pytest.raises(ProfileError):
        validate_profile(p)


def test_goals_capped_at_two():
    p = {**SYNTHETIC_BUSINESS_PROFILES["founder_strategic"],
         "goals": ["stay_conversant", "use_in_work", "strategic_calls"]}
    with pytest.raises(ProfileError):
        validate_profile(p)


def test_empty_multi_select_rejected():
    p = {**SYNTHETIC_BUSINESS_PROFILES["ops_healthcare"], "interests": []}
    with pytest.raises(ProfileError):
        validate_profile(p)


def test_optional_industry_allowed_absent():
    p = dict(SYNTHETIC_BUSINESS_PROFILES["strategy_consultant"])
    p["industry"] = None
    out = validate_profile(p)
    assert out["industry"] is None


def test_multi_select_dedupes_preserving_order():
    p = {**SYNTHETIC_BUSINESS_PROFILES["sales_low_fluency"],
         "interests": ["launches", "industry", "launches"]}
    out = validate_profile(p)
    assert out["interests"] == ["launches", "industry"]


# --- tech edition questionnaire ----------------------------------------------
def test_editions_include_tech_and_business():
    assert set(EDITIONS) == {"tech", "business"}


def test_valid_tech_profile_validates():
    p = {"role": "ml_engineer", "subfields": ["llms_nlp", "training"], "depth": "deep"}
    out = validate_profile(p, edition="tech")
    assert out["role"] == "ml_engineer" and out["subfields"] == ["llms_nlp", "training"]


def test_tech_role_required():
    p = {"subfields": ["rl"], "depth": "deep"}
    with pytest.raises(ProfileError):
        validate_profile(p, edition="tech")


def test_tech_rejects_invalid_option():
    p = {"role": "ml_engineer", "subfields": ["quantum_ml"], "depth": "deep"}  # not an option
    with pytest.raises(ProfileError):
        validate_profile(p, edition="tech")


def test_tech_rejects_deferred_keys():
    # stack/wants were trimmed from the tech questionnaire — they must now be rejected
    # as unknown keys, not silently accepted.
    p = {"role": "researcher", "subfields": ["rl"], "depth": "deep", "stack": ["pytorch"]}
    with pytest.raises(ProfileError):
        validate_profile(p, edition="tech")


def test_tech_has_no_goals_cap_but_business_does():
    # tech multi-selects are uncapped; business goals are capped at 2
    tech = {"role": "researcher", "subfields": ["llms_nlp", "vision", "rl", "rag", "agents"],
            "depth": "deep"}
    assert len(validate_profile(tech, edition="tech")["subfields"]) == 5


def test_unknown_edition_rejected():
    with pytest.raises(ProfileError):
        validate_profile({}, edition="crypto")


def test_questionnaire_shape_for_frontend():
    q = questionnaire("tech")
    assert [item["id"] for item in q] == ["role", "subfields", "depth"]
    role = q[0]
    assert role["type"] == "single" and {"key": "researcher",
                                         "label": "Researcher / scientist"} in role["options"]
    # business goals carries its ≤2 cap through to the frontend description
    bq = {item["id"]: item for item in questionnaire("business")}
    assert bq["goals"]["max_select"] == 2


# --- category weighting (the personalization lever) --------------------------
def test_category_weights_boost_selected_only():
    prof = validate_profile(SYNTHETIC_BUSINESS_PROFILES["product_power_user"])
    w = category_weights(prof)  # interests: launches, adoption, how_to -> Launch/Adoption/Productivity
    assert w["Launch"] > 1.0 and w["Adoption"] > 1.0 and w["Productivity"] > 1.0
    assert w["Policy"] == 1.0 and w["Industry"] == 1.0


def test_profile_brief_includes_role_and_industry():
    brief = profile_brief(validate_profile(SYNTHETIC_BUSINESS_PROFILES["founder_strategic"]))
    assert "Founder" in brief
    assert "Finance" in brief  # industry present


def test_profile_brief_omits_absent_industry():
    p = dict(SYNTHETIC_BUSINESS_PROFILES["strategy_consultant"])
    p["industry"] = None
    brief = profile_brief(validate_profile(p))
    assert "Industry:" not in brief


# --- per-reader selection lever ----------------------------------------------
def _week_items():
    # one strong + one weak item per category, distinct urls
    cats = ["Launch", "Industry", "Adoption", "Policy", "Productivity", "Analysis"]
    items = []
    for c in cats:
        items.append({"_id": f"{c}-hi", "url": f"https://e/{c}-hi", "title": f"{c} big",
                      "source": "S", "brief": "b", "category": c, "score": 8})
        items.append({"_id": f"{c}-lo", "url": f"https://e/{c}-lo", "title": f"{c} small",
                      "source": "S", "brief": "b", "category": c, "score": 5})
    return items


def test_select_prefers_readers_categories():
    # product_power_user wants Launch/Adoption/Productivity
    prof = validate_profile(SYNTHETIC_BUSINESS_PROFILES["product_power_user"])
    top = select_for_profile(prof, _week_items(), n=4)
    cats = {it["category"] for it in top}
    assert cats <= {"Launch", "Adoption", "Productivity"}  # all from preferred cats


def test_select_differs_across_contrasting_profiles():
    items = _week_items()
    a = {it["_id"] for it in select_for_profile(
        validate_profile(SYNTHETIC_BUSINESS_PROFILES["product_power_user"]), items, n=5)}
    b = {it["_id"] for it in select_for_profile(
        validate_profile(SYNTHETIC_BUSINESS_PROFILES["founder_strategic"]), items, n=5)}
    assert a != b  # contrasting profiles get different pools


def test_high_score_offcategory_can_outrank_weak_preferred():
    # a score-10 Policy item (10*1.0=10) beats a score-4 Launch item (4*2.0=8) even for
    # a Launch-lover — a genuinely big story isn't buried by category preference.
    prof = validate_profile(SYNTHETIC_BUSINESS_PROFILES["product_power_user"])  # no Policy
    items = [
        {"_id": "l", "url": "u2", "category": "Launch", "score": 4, "brief": "b"},
        {"_id": "p", "url": "u", "category": "Policy", "score": 10, "brief": "b"},
    ]
    top = select_for_profile(prof, items, n=1)
    assert top[0]["_id"] == "p"


# --- citations / grounding ---------------------------------------------------
def test_extract_citations_splits_valid_and_invalid():
    valid, invalid = extract_citations("arc [1] and [3] but also [9] and dup [1]", n_items=4)
    assert valid == [1, 3]
    assert invalid == [9]


def _report(body, n_items, key="x"):
    items = [{"_id": f"i{i}", "title": f"Item {i}", "url": f"https://e/{i}", "source": "S",
              "brief": "b", "category": "Launch"} for i in range(1, n_items + 1)]
    cited, _ = extract_citations(body, n_items)
    return WeeklyReport(profile_key=key, body=body, cited=cited, items=items, model="m")


def test_verify_citations_ok_when_all_in_range():
    v = verify_citations(_report("see [1] and [2]", 3))
    assert v["ok"] is True and v["cited_count"] == 2


def test_verify_citations_fails_on_out_of_range():
    v = verify_citations(_report("see [5]", 3))
    assert v["ok"] is False and v["invalid"] == [5]


def test_verify_citations_fails_when_nothing_cited():
    v = verify_citations(_report("a pure recap with no markers", 3))
    assert v["ok"] is False and v["cited_count"] == 0


# --- swap-test metric --------------------------------------------------------
def test_featured_overlap_metric():
    a = _report("[1] [2] [3]", 5, "a")
    b = _report("[3] [4] [5]", 5, "b")
    assert featured_overlap(a, b) == round(1 / 5, 2)  # one shared (3) of five total
    assert featured_overlap(a, a) == 1.0


# --- telegram rendering (bold + escape + real source links) ------------------
def test_render_telegram_html_bolds_escapes_and_appends_real_sources():
    rep = _report("**The week in one line** AT&T shipped agents [1] & more [2]", 2)
    html = render_weekly_telegram_html(rep)
    assert "<b>The week in one line</b>" in html  # markdown bold -> HTML bold
    assert "AT&amp;T" in html                      # ampersand escaped
    assert "<b>Sources</b>" in html
    assert "https://e/1" in html and "https://e/2" in html  # links from items, not model


# --- PDF/HTML report rendering -----------------------------------------------
def test_render_weekly_html_structures_sections_and_sources():
    body = (
        "Agents went mainstream for builders this week [1].\n\n"     # headerless one-line intro
        "**Your Highlights This Week**\n\n"
        "- Two labs shipped agent platforms [1][2].\n"
        "- Pricing pressure is building [2].\n\n"
        "**Put It to Work**\n\nWire item [1] into your eval harness this week.\n\n"
        "**Worth a Closer Look**\n\n- Read [2] in full for the pricing detail.\n\n"
        "**Your Talking Point** Lead with the agent shift [1]."
    )
    html = render_weekly_html(_report(body, 2))
    assert "<!doctype html>" in html and "</html>" in html
    assert 'class="lede"' in html                        # headerless intro -> lede
    assert "<h2>Your Highlights This Week</h2>" in html   # bold header -> styled h2
    assert "<ul><li>" in html                             # highlights render as bullets
    assert 'class="callout work"' in html                 # Put It to Work -> light callout
    assert 'class="callout talking"' in html              # Your Talking Point -> dark callout
    assert '<sup><a href="#s1">1</a></sup>' in html       # [1] -> superscript source link
    assert 'id="s1"' in html and "https://e/1" in html    # anchored, real link from item


def test_render_weekly_html_escapes_content():
    html = render_weekly_html(_report("A < B & C [1]", 1))  # headerless intro
    assert "A &lt; B &amp; C" in html  # no raw < or & leaks into the HTML


def test_citation_run_collapses_to_one_superscript():
    # [5][7] must not render as two adjacent superscripts that read like "57"
    html = render_weekly_html(_report("**The week in one line** Big moves [5][7] land", 7))
    assert '<sup><a href="#s5">5</a>,<a href="#s7">7</a></sup>' in html


def test_duplicate_section_headers_merged():
    body = ("**The week in one line** lede [1]\n\n"
            "**What connected**\n\narc one [1]\n\n"
            "**What connected**\n\narc two [2]")
    html = render_weekly_html(_report(body, 2))
    assert html.count("<h2>What connected</h2>") == 1  # repeated header merged
    assert "arc one" in html and "arc two" in html      # both paragraphs kept


# --- report persistence doc builder ------------------------------------------
def test_build_report_doc_shape_and_id():
    rep = _report("**The week in one line** A [1] and B [2]", 2, key="sales_low_fluency")
    doc = _build_report_doc(rep, week_start="2026-05-28", week_end="2026-06-04",
                            recipient="sales_low_fluency", pdf=b"%PDF-fake")
    assert doc["_id"] == "business:sales_low_fluency:2026-06-04"
    assert doc["recipient"] == "sales_low_fluency"
    assert doc["week_start"] == "2026-05-28" and doc["week_end"] == "2026-06-04"
    assert doc["article_ids"] == ["i1", "i2"]   # cited items linked by their _id
    assert doc["pdf"] == b"%PDF-fake" and doc["pdf_size"] == 9
    assert doc["word_count"] > 0 and len(doc["sources"]) == 2


def test_build_report_doc_summarizes_qa_when_given():
    rep = _report("**The week in one line** A [1]", 1)
    qa = {"passed": True, "grounding": {"verdict": "pass"},
          "rubric": {"scores": {"voice": 5}}, "content": {"ok": True}}
    doc = _build_report_doc(rep, week_start="2026-05-28", week_end="2026-06-04",
                            recipient="r", qa=qa)
    assert doc["qa"]["passed"] is True and doc["qa"]["grounding"] == "pass"
    assert doc["qa"]["rubric_scores"] == {"voice": 5} and doc["qa"]["content_ok"] is True
    assert doc["pdf"] is None and doc["pdf_size"] == 0   # no pdf passed


# --- tech weekly: profile brief, relevance lever, edition-aware render -------
_TECH_PROF = {"role": "ml_engineer", "subfields": ["inference_systems", "agents"], "depth": "deep"}


def _mk_report(edition, body, cited, items, profile):
    return WeeklyReport(profile_key="k", body=body, cited=cited, items=items,
                        model="m", profile=profile, edition=edition)


def test_profile_brief_tech_renders_and_does_not_crash():
    # the business profile_brief path would KeyError on tech depth keys; edition-aware must not.
    pb = profile_brief(validate_profile(_TECH_PROF, "tech"), "tech")
    assert "ML engineer" in pb and "Inference" in pb and "deep technical" in pb


def test_subfield_match_lever():
    p = validate_profile(_TECH_PROF, "tech")
    assert subfield_match(p, "vLLM adds speculative decoding, kv cache throughput") is True
    assert subfield_match(p, "a robotics manipulation policy for embodied control") is False


def test_select_for_profile_tech_boosts_matched_subfields():
    items = [
        {"_id": "a", "title": "vLLM speculative decoding", "brief": "kv cache throughput",
         "llm_score": 70},                                                   # inference -> 140
        {"_id": "b", "title": "robotics manipulation policy", "brief": "embodied", "llm_score": 95},  # 95
        {"_id": "c", "title": "agent framework tool use", "brief": "function calling", "llm_score": 60},  # 120
    ]
    order = [it["_id"] for it in select_for_profile(validate_profile(_TECH_PROF, "tech"),
                                                    items, n=3, edition="tech")]
    assert order == ["a", "c", "b"]   # matched-subfield items outrank a higher-scored off-topic one


def test_section_class_maps_both_editions():
    assert _section_class("Put It to Work") == "work"      # business do-this
    assert _section_class("Worth Trying") == "work"         # tech do-this
    assert _section_class("Your Talking Point") == "talking"
    assert _section_class("One to Watch") == "talking"
    assert _section_class("What Shipped") is None
    assert _section_class("Worth a Closer Look") is None


def test_render_tech_single_has_tech_kicker_and_anchors():
    items = [{"_id": "a", "title": "T", "url": "http://x/a", "source": "S"}]
    r = _mk_report("tech", "Lede.\n\n**What Shipped**\n- A thing [1].", [1], items,
                   validate_profile(_TECH_PROF, "tech"))
    html = render_weekly_html(r)
    assert "Deep Tech · Weekly" in html and 'href="#s1"' in html and 'id="s1"' in html


def test_render_combined_namespaces_anchors_and_orders_tech_first():
    titems = [{"_id": "t", "title": "TechItem", "url": "http://x/t", "source": "S"}]
    bitems = [{"_id": "b", "title": "BizItem", "url": "http://x/b", "source": "S"}]
    tr = _mk_report("tech", "L.\n\n**What Shipped**\n- x [1].", [1], titems,
                    validate_profile(_TECH_PROF, "tech"))
    br = _mk_report("business", "L.\n\n**Your Highlights This Week**\n- y [1].", [1], bitems,
                    validate_profile(SYNTHETIC_BUSINESS_PROFILES["founder_strategic"], "business"))
    html = render_weekly_combined_html([br, tr])   # passed out of order; renderer sorts tech-first
    assert 'href="#st1"' in html and 'id="st1"' in html      # tech anchors namespaced 'st'
    assert 'href="#sb1"' in html and 'id="sb1"' in html      # business anchors namespaced 'sb'
    assert "#s1" not in html.replace("#st1", "").replace("#sb1", "")  # no bare colliding anchor
    assert html.find(">Deep Tech<") < html.find(">AI for Professionals<")


# --- tech golden-set + self-repair (improvements batch) ----------------------
def test_synthetic_tech_profiles_validate():
    from app.reports.profiles import SYNTHETIC_TECH_PROFILES
    for key, prof in SYNTHETIC_TECH_PROFILES.items():
        validate_profile(prof, edition="tech")  # raises ProfileError if a key/option drifted


def test_golden_week_tech_shape():
    from app.reports.weekly_qa import GOLDEN_WEEK_TECH
    valid_cats = {"Research", "Release", "Safety", "Tooling", "Industry", "Analysis"}
    assert len(GOLDEN_WEEK_TECH) >= 6
    for it in GOLDEN_WEEK_TECH:
        assert it.get("llm_score") and it.get("brief") and it.get("title") and it.get("url")
        assert it.get("category") in valid_cats   # tech relevance + judges expect a category


def test_repair_grounding_noop_when_nothing_flagged():
    # empty flag list -> returns the original report unchanged, no LLM call (hermetic)
    from app.reports.weekly import repair_grounding
    import asyncio
    items = [{"_id": "a", "title": "T", "url": "http://x/a", "source": "S"}]
    r = _mk_report("tech", "Lede.\n\n**What Shipped**\n- A [1].", [1], items,
                   validate_profile(_TECH_PROF, "tech"))
    out = asyncio.run(repair_grounding(r, []))
    assert out is r
