"""PR URL parsing and the one GitHub call this service makes."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

import httpx

from gh_approver.config import settings

log = logging.getLogger(__name__)

# github.com/<owner>/<repo>/pull/<n>, tolerating www., a trailing slash, and the
# suffixes you get from copying the address bar mid-review (/files, #discussion_r..., ?w=1).
_PR_URL = re.compile(
    r"^https?://(?:www\.)?github\.com/"
    r"(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)/"
    r"(?P<repo>[A-Za-z0-9._-]+?)(?:\.git)?/"
    r"pull/(?P<number>\d+)"
    r"(?:[/?#].*)?$",
    re.IGNORECASE,
)

# GitHub's wording for the self-approval refusal, as returned in `errors`:
#   422 {"message": "Unprocessable Entity",
#        "errors": ["Can not approve your own pull request"]}
# Matched loosely because the exact phrasing ("Can not" vs "Cannot") has changed before.
_SELF_APPROVAL = re.compile(r"approve\s+your\s+own", re.IGNORECASE)


class InvalidPRUrl(ValueError):
    pass


@dataclass(frozen=True)
class PRRef:
    owner: str
    repo: str
    number: int

    @property
    def slug(self) -> str:
        return f"{self.owner}/{self.repo}#{self.number}"


def parse_pr_url(url: str) -> PRRef:
    m = _PR_URL.match((url or "").strip())
    if not m:
        raise InvalidPRUrl("expected a URL like https://github.com/owner/repo/pull/123")
    return PRRef(owner=m.group("owner"), repo=m.group("repo"), number=int(m.group("number")))


@dataclass
class ApproveResult:
    ok: bool
    # Machine-readable failure class, so the caller maps to an HTTP status without
    # re-parsing prose. One of: self_approval, bad_token, forbidden, not_found,
    # unprocessable, rate_limited, github_error, network.
    reason: str | None = None
    http_status: int | None = None
    review_id: int | None = None
    review_url: str | None = None
    # The login GitHub attributes the review to. This is the PAT's REAL identity as
    # reported back by the API, not the key the request asked for — the whole point of
    # recording it is to catch a config entry whose token belongs to someone else.
    reviewer: str | None = None
    error: str | None = None


def _messages(payload: Any) -> list[str]:
    """Every human-readable string GitHub put in the error body."""
    if not isinstance(payload, dict):
        return []
    out: list[str] = []
    if payload.get("message"):
        out.append(str(payload["message"]).strip())
    for err in payload.get("errors") or []:
        if isinstance(err, dict):
            detail = err.get("message") or err.get("code")
            if detail:
                out.append(str(detail).strip())
        elif err:
            out.append(str(err).strip())
    return [s for s in out if s]


def _classify(status: int, payload: Any, raw: str, username: str) -> tuple[str, str]:
    """(reason, human-readable error) for a non-2xx GitHub response."""
    parts = _messages(payload)
    blob = " ".join(parts) or raw[:300]

    # Checked first: a 422 that is specifically "you opened this PR". For a tool whose
    # whole premise is several accounts, picking the account that authored the PR is
    # the single most likely mistake, and GitHub's own wording ("Unprocessable Entity")
    # does not say so unless you read the nested `errors` array.
    if _SELF_APPROVAL.search(blob):
        return (
            "self_approval",
            f"GitHub refused: '{username}' is the author of this pull request, and "
            f"nobody can approve their own PR. Retry with a different account from "
            f"the config.",
        )

    msg = " — ".join(parts) or raw[:300] or "no details returned"
    if status == 401:
        return "bad_token", f"HTTP 401: {msg} (the PAT for '{username}' is invalid, expired or revoked)"
    if status == 403:
        return "forbidden", (
            f"HTTP 403: {msg} (the PAT for '{username}' lacks 'Pull requests: Read and write' "
            f"on this repo, or it is rate limited)"
        )
    if status == 404:
        return "not_found", (
            f"HTTP 404: {msg} (no such PR, or it is not visible to '{username}' — "
            f"check the token's repo scope)"
        )
    if status == 422:
        return "unprocessable", (
            f"HTTP 422: {msg} (GitHub accepted the request but would not create the "
            f"review — e.g. the PR is closed, merged, or a draft)"
        )
    if status == 429:
        return "rate_limited", f"HTTP 429: {msg}"
    return "github_error", f"HTTP {status}: {msg}"


async def approve_pr(pr: PRRef, pat: str, username: str, comment: str | None = None) -> ApproveResult:
    """Submit an APPROVE review. Never raises for an API-level failure — the caller
    has to record the outcome either way, so problems come back as ApproveResult."""
    url = f"{settings.github_api_base}/repos/{pr.owner}/{pr.repo}/pulls/{pr.number}/reviews"
    headers = {
        "Authorization": f"Bearer {pat}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "pr-auto-approver",
    }
    body: dict[str, Any] = {"event": "APPROVE"}
    if comment:
        body["body"] = comment

    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            resp = await client.post(url, headers=headers, json=body)
    except httpx.TimeoutException:
        return ApproveResult(
            ok=False, reason="network",
            error=f"timed out after {settings.request_timeout_seconds}s calling GitHub",
        )
    except httpx.HTTPError as e:
        return ApproveResult(ok=False, reason="network", error=f"could not reach GitHub: {e}")

    try:
        payload = resp.json()
    except ValueError:
        payload = None

    if resp.status_code >= 400:
        reason, error = _classify(resp.status_code, payload, resp.text, username)
        return ApproveResult(ok=False, reason=reason, http_status=resp.status_code, error=error)

    data = payload if isinstance(payload, dict) else {}
    return ApproveResult(
        ok=True,
        http_status=resp.status_code,
        review_id=data.get("id"),
        review_url=data.get("html_url"),
        reviewer=(data.get("user") or {}).get("login"),
    )
