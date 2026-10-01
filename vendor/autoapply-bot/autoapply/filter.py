"""Job filter and scoring engine. Ported from the forked AutoApply's
core/filter.py, unchanged apart from one thing: `score_job` used to take a
live `db.Database` and call `db.exists()` itself (sync SQLite). Our db layer
is async (Mongo), so the dedup check is now the caller's job — pass the
precomputed `already_applied` bool instead of a db handle. Everything else
(scoring weights, disqualifiers, ATS detection) is identical.
"""
from __future__ import annotations

import re
import uuid
from urllib.parse import urlparse
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from autoapply.config import AppConfig
    from autoapply.search.base import RawJob


@dataclass
class ScoredJob:
    """A job after scoring — includes match score and pass/fail verdict."""

    id: str
    raw: "RawJob"
    score: int
    pass_filter: bool
    skip_reason: str | None


ATS_FINGERPRINTS = {
    "greenhouse.io": "greenhouse",
    "lever.co": "lever",
    "myworkdayjobs.com": "workday",
    "ashbyhq.com": "ashby",
    "taleo.net": "taleo",
    "icims.com": "icims",
    "smartrecruiters.com": "smartrecruiters",
    "smartr.me": "smartrecruiters",
    "linkedin.com/jobs": "linkedin",
    "linkedin.com": "linkedin",
    "indeed.com": "indeed",
}


def detect_ats(url: str) -> str | None:
    """Match on the HOSTNAME, not the whole URL: redirect and sign-in links
    carry their destination in the query string (LinkedIn's /safety/go/?url=,
    Indeed's secure.indeed.com/auth?continue=...), so a substring check
    reported the wrapper as whatever ATS it happened to mention."""
    host = (urlparse(url.strip()).hostname or "").lower()
    if not host:
        return None
    for fingerprint, ats in ATS_FINGERPRINTS.items():
        domain = fingerprint.split("/", 1)[0]
        if host == domain or host.endswith("." + domain):
            return ats
    return None


def _has_phrase(text: str, phrase: str) -> bool:
    """Case-insensitive whole-word/phrase match. The original used plain
    substring checks everywhere, which silently misfire: blacklisting "ST
    Engineering" also blocked "East Engineering"/"Coast Engineering",
    excluding "intern" dropped every "international" role, and including "ai"
    matched "maintain"/"email". Word boundaries are alphanumeric-only, so
    "C++" and "Node.js" still match as phrases."""
    phrase = phrase.strip().lower()
    if not phrase:
        return False
    return re.search(
        r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", text.lower()
    ) is not None


def score_job(
    raw_job: "RawJob",
    config: "AppConfig",
    already_applied: bool = False,
) -> ScoredJob:
    """Score a job against user criteria and return a ScoredJob.

    Scoring breakdown (0-100): title match (0-35), salary match (0-20),
    location match (0-20), keyword match (0-25). Hard disqualifiers
    (score=0): excluded keyword, blacklisted company, already applied.
    """
    job_id = str(uuid.uuid4())
    criteria = config.search_criteria

    title_lower = raw_job.title.lower()
    desc_lower = raw_job.description.lower()
    combined_lower = f"{title_lower} {desc_lower}"

    if already_applied:
        return ScoredJob(
            id=job_id, raw=raw_job, score=0,
            pass_filter=False, skip_reason="Already applied or skipped",
        )

    for blacklisted in config.company_blacklist:
        if _has_phrase(raw_job.company, blacklisted):
            return ScoredJob(
                id=job_id, raw=raw_job, score=0,
                pass_filter=False,
                skip_reason=f"Blacklisted company: {blacklisted}",
            )

    for kw in criteria.keywords_exclude:
        if _has_phrase(combined_lower, kw):
            return ScoredJob(
                id=job_id, raw=raw_job, score=0,
                pass_filter=False,
                skip_reason=f"Excluded keyword: {kw}",
            )

    # --- Location: hard disqualifier, not just a scoring input ---
    #
    # Originally, an unmatched location only cost you 0/20 points — with no
    # salary_min set (title 35 + salary 20 = 55 alone), a job on the wrong
    # continent could still clear a min_match_score of 50+ purely on title +
    # "no salary preference" credit, regardless of location. Flagged after
    # the first real search-preview run (2026-09-26): several US on-site
    # roles passed a Singapore+Remote search this way. Now treated like
    # blacklisted companies/excluded keywords — a real disqualifier — with
    # one carve-out: an empty `locations` list and no `remote_only` means the
    # user hasn't expressed a location preference at all, so nothing to
    # disqualify against.
    job_location_lower = raw_job.location.lower()
    location_score = 0
    if criteria.remote_only:
        if _has_phrase(job_location_lower, "remote"):
            location_score = 20
    elif not criteria.locations:
        location_score = 20  # no preference expressed — don't gate on it
    else:
        if any(_has_phrase(job_location_lower, loc) for loc in criteria.locations):
            location_score = 20
        elif any(
            _has_phrase(job_location_lower, loc.split(",")[-1])
            for loc in criteria.locations
            if "," in loc
        ):
            location_score = 10  # same-country partial match — still counts

    if location_score == 0:
        wanted = "remote" if criteria.remote_only else ", ".join(criteria.locations)
        return ScoredJob(
            id=job_id, raw=raw_job, score=0,
            pass_filter=False,
            skip_reason=f"Location mismatch: job is in '{raw_job.location}', wanted {wanted}",
        )

    score = location_score

    # Exact match against ANY target first, then partial. The original checked
    # targets in order and stopped at the first partial hit, so scores
    # depended on list order: with titles ["AI Engineer", "Machine Learning
    # Engineer"], a "Machine Learning Engineer" posting matched "AI Engineer"
    # partially on the word "engineer" (20) and never reached its own exact
    # match (35).
    title_words = set(title_lower.split())
    targets = [t.lower() for t in criteria.job_titles]
    if any(_has_phrase(title_lower, t) for t in targets):
        score += 35
    elif any(
        len(set(t.split()) & title_words) >= len(t.split()) * 0.5 for t in targets
    ):
        score += 20

    if criteria.salary_min is None:
        score += 20
    elif raw_job.salary is None:
        score += 10
    else:
        salary_num = _extract_salary_number(raw_job.salary)
        if salary_num is not None and salary_num >= criteria.salary_min:
            score += 20
        elif salary_num is None:
            score += 10

    kw_score = 0
    for kw in criteria.keywords_include:
        if _has_phrase(combined_lower, kw):
            kw_score += 5
    score += min(kw_score, 25)

    min_score = config.bot.min_match_score
    pass_filter = score >= min_score
    skip_reason = None if pass_filter else f"Score {score} below threshold {min_score}"

    return ScoredJob(
        id=job_id, raw=raw_job, score=score,
        pass_filter=pass_filter, skip_reason=skip_reason,
    )


def _extract_salary_number(salary_str: str) -> int | None:
    """Extract an annual salary number from strings like "$120,000", "$120K",
    "$60/hr", "120000-150000". Returns the lower bound as an annual integer,
    or None if unparsable."""
    cleaned = salary_str.replace(",", "").replace("$", "").strip().lower()

    numbers = re.findall(r"[\d.]+", cleaned)
    if not numbers:
        return None

    try:
        value = float(numbers[0])
    except ValueError:
        return None

    if "k" in cleaned:
        value *= 1000

    if "/hr" in cleaned or "per hour" in cleaned or "hourly" in cleaned:
        value *= 2080

    return int(value)
