"""FastAPI app for the GitHub PR auto-approver.

Mounted at /gh by app/main.py. Two endpoints: a health check and POST /approve.

No database, no scheduler, no background work — a request comes in, one GitHub call
goes out, and both ends of it are written to the log. That is the whole service.
"""
from __future__ import annotations

import logging
import time
from typing import Any

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from gh_approver import audit
from gh_approver.accounts import AccountsConfigError, get_account, known_usernames
from gh_approver.config import settings
from gh_approver.github import InvalidPRUrl, approve_pr, parse_pr_url

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("gh-approver")

app = FastAPI(title="GitHub PR Auto-Approver")

# reason -> HTTP status. Failures where the caller got something wrong map to 4xx;
# failures where our stored credential or GitHub itself is the problem map to 5xx,
# because the caller cannot fix those by changing the request.
_STATUS: dict[str, int] = {
    "invalid_url": 400,
    "unknown_account": 404,
    "self_approval": 409,
    "not_found": 404,
    "unprocessable": 422,
    "rate_limited": 429,
    "bad_token": 502,
    "forbidden": 502,
    "github_error": 502,
    "config_error": 500,
    "network": 504,
}


class ApproveRequest(BaseModel):
    url: str = Field(..., description="https://github.com/owner/repo/pull/123")
    username: str = Field(..., min_length=1, description="which configured account to approve as")
    comment: str | None = Field(default=None, max_length=65536)


def _client_ip(request: Request) -> str | None:
    """Render sits behind a proxy, so the socket peer is the proxy. Prefer the first
    X-Forwarded-For hop, which is the real caller."""
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else None


def _fail(request_id: str, reason: str, error: str, **extra: Any) -> JSONResponse:
    return JSONResponse(
        status_code=_STATUS.get(reason, 500),
        content={"ok": False, "request_id": request_id, "reason": reason, "error": error, **extra},
    )


@app.get("/health")
async def health() -> dict[str, Any]:
    """Unauthenticated liveness. Reports whether the service is usable at all —
    account COUNT only, never names or tokens."""
    try:
        accounts = len(known_usernames())
        config_ok, config_error = True, None
    except AccountsConfigError as e:
        accounts, config_ok, config_error = 0, False, str(e)
    return {
        "ok": True,
        "accounts": accounts,
        "config_ok": config_ok,
        "config_error": config_error,
        "auth_configured": bool(settings.api_key),
    }


@app.post("/approve")
async def approve(
    body: ApproveRequest,
    request: Request,
    x_api_key: str | None = Header(default=None, alias="x-api-key"),
) -> JSONResponse:
    request_id = audit.new_request_id()
    client_ip = _client_ip(request)

    # Fail CLOSED on a missing key. An unset GH_API_KEY leaves an endpoint that can
    # approve PRs on every configured account open to anyone with the URL, so it is
    # treated as "service not configured", not as "no auth required".
    if not settings.api_key:
        log.error("[gh %s] rejected: GH_API_KEY is not set — /approve is disabled", request_id)
        return _fail(request_id, "config_error",
                     "GH_API_KEY is not configured; /approve is disabled")
    if x_api_key != settings.api_key:
        # Logged as its own audit event: a bad key on this endpoint is worth noticing.
        log.warning("[gh %s] REJECTED bad api key ip=%s url=%s", request_id, client_ip, body.url)
        return JSONResponse(status_code=401,
                            content={"ok": False, "request_id": request_id,
                                     "reason": "unauthorized", "error": "invalid api key"})

    audit.begin(request_id=request_id, url=body.url, username=body.username, client_ip=client_ip)
    started = time.perf_counter()

    def elapsed_ms() -> int:
        return int((time.perf_counter() - started) * 1000)

    # --- resolve the account before parsing the URL: a typo'd key is the cheaper
    #     failure to report, and it needs no network call either way ---
    try:
        account = get_account(body.username)
    except AccountsConfigError as e:
        audit.finish(request_id=request_id, status="failed", reason="config_error",
                     error=str(e), duration_ms=elapsed_ms())
        return _fail(request_id, "config_error", str(e))

    if account is None:
        error = f"no account named {body.username!r} in the config"
        audit.finish(request_id=request_id, status="rejected", reason="unknown_account",
                     error=error, duration_ms=elapsed_ms())
        # The configured usernames are not secret (the tokens are) and listing them
        # turns a typo into a one-look fix.
        return _fail(request_id, "unknown_account", error,
                     known_usernames=known_usernames())

    try:
        pr = parse_pr_url(body.url)
    except InvalidPRUrl as e:
        audit.finish(request_id=request_id, status="rejected", reason="invalid_url",
                     error=str(e), duration_ms=elapsed_ms())
        return _fail(request_id, "invalid_url", f"could not parse {body.url!r}: {e}")

    result = await approve_pr(pr, pat=account.pat, username=account.username, comment=body.comment)
    duration_ms = elapsed_ms()

    if not result.ok:
        audit.finish(request_id=request_id, status="failed", reason=result.reason,
                     http_status=result.http_status, error=result.error, duration_ms=duration_ms)
        return _fail(request_id, result.reason or "github_error", result.error or "unknown error",
                     pr=pr.slug, username=account.username)

    audit.finish(request_id=request_id,
                 status="already_approved" if result.reason == "already_approved" else "approved",
                 reason=result.reason, http_status=result.http_status,
                 review_id=result.review_id, review_url=result.review_url,
                 reviewer=result.reviewer, duration_ms=duration_ms)
    return JSONResponse(
        status_code=200,
        content={
            "ok": True,
            # "already_approved" when this token had already approved the current
            # head and no new review was created (the ids below are the existing one's).
            **({"reason": result.reason} if result.reason else {}),
            "request_id": request_id,
            "pr": pr.slug,
            "url": body.url,
            # What the request asked for vs. who GitHub actually recorded the review as.
            # They differ when a config entry's token belongs to a different account.
            "username": account.username,
            "reviewer": result.reviewer,
            "review_id": result.review_id,
            "review_url": result.review_url,
            "duration_ms": duration_ms,
        },
    )
