"""Cross-platform duplicate detection (2026-10-02).

The same role is often posted on LinkedIn AND Indeed (live example: Unison
Group's "AI Engineer (Generative AI / AI-ML / Microsoft Copilot)" on LinkedIn
and "AI Engineer (GenAI)" on Indeed). Dedup by (external_id, platform) can't
see that, so the bot could apply to one role twice. Before any LLM call, a new
job is compared with applications already made or pending at the same company:

- titles nearly identical (similarity ≥ DUPLICATE_AT) → recorded as
  `duplicate` and skipped (no LLM spend, no review);
- similar (≥ SIMILAR_AT) → still reviewed, with a warning naming the earlier
  application, so the owner decides.
"""
from __future__ import annotations

import re

DUPLICATE_AT = 0.8
SIMILAR_AT = 0.4
# Applications that mean "already applied / about to": a skipped, failed or
# closed one doesn't block a second chance. `applied_manually` is the owner
# applying by hand from the manual list (/autoapply done <id>).
ACTIVE_STATUSES = ("applied", "unconfirmed", "approved", "applying", "pending_review", "needs_answers",
                   "applied_manually")

_COMPANY_SUFFIXES = re.compile(
    r"\b(pte\.?|ltd\.?|limited|inc\.?|llc|llp|plc|corp\.?|corporation|co\.?|company|"
    r"private|pvt\.?|gmbh|s\.?a\.?|b\.?v\.?|holdings?|singapore|sg|asia|apac)\b", re.I)
_STOPWORDS = {"a", "an", "and", "the", "of", "for", "in", "at", "to", "with", "on", "or",
              "role", "position", "job", "m", "f", "x", "w"}
# Words that look different but mean the same in titles.
_SYNONYMS = {"genai": "generative", "gen": "generative", "ml": "machine", "ai": "ai",
             "sr": "senior", "jr": "junior", "eng": "engineer", "dev": "developer",
             "swe": "software"}


def normalize_company(name: str) -> str:
    """"Unison Group Pte. Ltd." -> "unison group"."""
    n = _COMPANY_SUFFIXES.sub(" ", (name or "").lower())
    n = re.sub(r"[^a-z0-9]+", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def title_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (title or "").lower())
    return {_SYNONYMS.get(w, w) for w in words if w not in _STOPWORDS}


def title_similarity(a: str, b: str) -> float:
    """Jaccard overlap of meaningful title words. Relative to the union, not
    the shorter title: "AI Engineer Intern" vs "AI Engineer" must NOT read as
    the same role (0.67 -> a warning, never an auto-skip)."""
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def best_match(company: str, title: str, candidates) -> tuple[object | None, float]:
    """The most similar earlier application at the same company, and its
    similarity. `candidates` are Application models (or anything with
    .company / .job_title)."""
    key = normalize_company(company)
    best, score = None, 0.0
    for app in candidates:
        if not key or normalize_company(app.company) != key:
            continue
        s = title_similarity(title, app.job_title)
        if s > score:
            best, score = app, s
    return best, score
