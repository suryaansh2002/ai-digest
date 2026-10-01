"""Tests for autoapply/filter.py's score_job/detect_ats — including the
location-as-hard-disqualifier fix (2026-09-26) that closed the gap where a
job on the wrong continent could still pass purely on title + "no salary
preference" credit. See docs/decisions.md's "Optimizations" section for the history.
"""
from __future__ import annotations

from autoapply.filter import detect_ats, score_job
from autoapply.search.base import RawJob


def _job(**overrides) -> RawJob:
    defaults = dict(
        title="AI Engineer", company="Acme", location="Singapore",
        salary=None, description="Build AI systems.", apply_url="https://x",
        platform="indeed", external_id="ext-1", posted_at=None,
    )
    defaults.update(overrides)
    return RawJob(**defaults)


class _Criteria:
    def __init__(self, **kw):
        self.job_titles = kw.get("job_titles", ["AI Engineer"])
        self.locations = kw.get("locations", ["Singapore", "Remote"])
        self.remote_only = kw.get("remote_only", False)
        self.salary_min = kw.get("salary_min", None)
        self.keywords_include = kw.get("keywords_include", [])
        self.keywords_exclude = kw.get("keywords_exclude", [])


class _BotConfig:
    def __init__(self, min_match_score=50):
        self.min_match_score = min_match_score


class _Config:
    def __init__(self, **kw):
        self.search_criteria = _Criteria(**kw)
        self.bot = _BotConfig(min_match_score=kw.get("min_match_score", 50))
        self.company_blacklist = kw.get("company_blacklist", [])


def test_matching_location_scores_and_passes():
    scored = score_job(_job(location="Singapore"), _Config())
    assert scored.pass_filter is True
    assert scored.score >= 50


def test_remote_job_matches_remote_in_locations_list():
    scored = score_job(_job(location="Remote"), _Config())
    assert scored.pass_filter is True


def test_mismatched_location_is_a_hard_disqualifier_even_with_no_salary_min():
    """The bug found in the first real search preview: a US on-site role with
    no salary floor used to pass purely on title(35) + salary(20)=55."""
    scored = score_job(
        _job(location="Palo Alto, CA", salary=None), _Config(salary_min=None),
    )
    assert scored.pass_filter is False
    assert scored.score == 0
    assert "Location mismatch" in scored.skip_reason


def test_same_country_partial_match_still_passes():
    scored = score_job(
        _job(location="Austin, Singapore"),  # contrived but exercises the ", "-split heuristic
        _Config(locations=["Austin, Singapore"]),
    )
    # Sanity: direct substring match takes priority anyway; use a real partial case instead.
    scored2 = score_job(
        _job(location="Some City, Singapore"),
        _Config(locations=["Other City, Singapore"]),
    )
    assert scored2.pass_filter is True  # same-country (10 pts) + title(35) + salary(20) = 65


def test_remote_only_disqualifies_onsite_job():
    scored = score_job(
        _job(location="Singapore"), _Config(remote_only=True),
    )
    assert scored.pass_filter is False
    assert "Location mismatch" in scored.skip_reason


def test_remote_only_passes_remote_job():
    scored = score_job(
        _job(location="Remote (Anywhere)"), _Config(remote_only=True),
    )
    assert scored.pass_filter is True


def test_no_location_preference_does_not_gate():
    scored = score_job(
        _job(location="Antarctica"), _Config(locations=[]),
    )
    assert scored.pass_filter is True  # nothing to disqualify against


def test_already_applied_disqualifies():
    scored = score_job(_job(), _Config(), already_applied=True)
    assert scored.pass_filter is False
    assert scored.skip_reason == "Already applied or skipped"


def test_exact_title_match_wins_regardless_of_target_order():
    """Real bug (2026-09-26): with targets ["AI Engineer", "Machine Learning
    Engineer"], a "Machine Learning Engineer" posting partially matched the
    FIRST target on "engineer" (20 pts) and never reached its own exact match
    (35 pts) — scored 60 instead of 75."""
    config = _Config(job_titles=["AI Engineer", "Machine Learning Engineer"])
    scored = score_job(_job(title="Machine Learning Engineer"), config)
    # location 20 + exact title 35 + no-salary-min 20
    assert scored.score == 75

    reordered = _Config(job_titles=["Machine Learning Engineer", "AI Engineer"])
    assert score_job(_job(title="Machine Learning Engineer"), reordered).score == 75


def test_blacklist_matches_whole_names_not_substrings():
    """"ST Engineering" must block ST Engineering (and its subsidiaries) but
    NOT "East Engineering"/"Coast Engineering" — plain substring matching did."""
    config = _Config(company_blacklist=["ST Engineering"])
    assert score_job(_job(company="ST Engineering"), config).pass_filter is False
    assert score_job(_job(company="ST Engineering Aerospace"), config).pass_filter is False
    assert score_job(_job(company="East Engineering Pte Ltd"), config).pass_filter is True
    assert score_job(_job(company="Coast Engineering"), config).pass_filter is True


def test_excluded_keyword_does_not_match_inside_other_words():
    config = _Config(keywords_exclude=["intern"])
    assert score_job(_job(title="AI Engineer", description="Join our international team"),
                     config).pass_filter is True
    assert score_job(_job(title="AI Engineer Intern"), config).pass_filter is False


def test_included_keyword_does_not_match_inside_other_words():
    base = score_job(_job(title="Backend Engineer", description="maintain email systems"),
                     _Config(job_titles=["Backend Engineer"])).score
    with_kw = score_job(_job(title="Backend Engineer", description="maintain email systems"),
                        _Config(job_titles=["Backend Engineer"], keywords_include=["ai"])).score
    assert with_kw == base  # "ai" inside "maintain"/"email" must not count
    hit = score_job(_job(title="Backend Engineer", description="build AI agents"),
                    _Config(job_titles=["Backend Engineer"], keywords_include=["ai"])).score
    assert hit == base + 5


def test_location_matches_whole_words():
    config = _Config(locations=["US"])
    assert score_job(_job(location="Austin, TX"), config).pass_filter is False


def test_partial_title_match_still_scores_when_no_exact_match():
    config = _Config(job_titles=["Senior Backend Engineer"])
    scored = score_job(_job(title="Backend Engineer II"), config)
    assert scored.score == 20 + 20 + 20  # location + partial title + no-salary-min


def test_blacklisted_company_disqualifies():
    scored = score_job(
        _job(company="BadCo"), _Config(company_blacklist=["BadCo"]),
    )
    assert scored.pass_filter is False
    assert "Blacklisted" in scored.skip_reason


def test_excluded_keyword_disqualifies():
    scored = score_job(
        _job(description="This role requires relocation"),
        _Config(keywords_exclude=["relocation"]),
    )
    assert scored.pass_filter is False
    assert "Excluded keyword" in scored.skip_reason


def test_salary_below_minimum_still_passes_with_partial_credit():
    """Below-minimum salary costs points but isn't a hard disqualifier —
    unlike location, this wasn't flagged as a bug, so left unchanged."""
    scored = score_job(
        _job(location="Singapore", salary="$50,000"),
        _Config(salary_min=100000),
    )
    assert scored.score > 0  # title(35) + location(20) + salary(0) + kw(0) = 55
    assert scored.pass_filter is True


def test_detect_ats_variants():
    assert detect_ats("https://boards.greenhouse.io/acme/jobs/1") == "greenhouse"
    assert detect_ats("https://jobs.lever.co/acme/1") == "lever"
    assert detect_ats("https://acme.myworkdayjobs.com/en-US/acme/job/1") == "workday"
    assert detect_ats("https://jobs.ashbyhq.com/acme/1") == "ashby"
    assert detect_ats("https://example.com/careers") is None
