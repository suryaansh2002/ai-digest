"""The audit trail: structured stdout logging, no datastore.

Required, not optional — one endpoint can approve pull requests across several
accounts, so there has to be a record of what was approved, when, and by which
identity. On Render that record is the service's log stream.

Each request emits TWO lines sharing a request id:

  begin()  -> logged BEFORE the GitHub call
  finish() -> logged after, with the outcome

Logging the attempt first means a crash, a timeout or a container restart mid-call
still leaves a trace. A `begin` line with no matching `finish` is itself the signal
that something died between the two.

PATs are never logged. `username` is what the request asked for; `reviewer` is who
GitHub actually attributed the review to.
"""
from __future__ import annotations

import logging
import uuid

log = logging.getLogger("gh-approver.audit")


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]


def begin(
    *,
    request_id: str,
    url: str,
    username: str,
    client_ip: str | None,
) -> None:
    log.info(
        "[gh %s] REQUEST as=%s ip=%s url=%s",
        request_id, username, client_ip or "-", url,
    )


def finish(
    *,
    request_id: str,
    status: str,
    reason: str | None = None,
    http_status: int | None = None,
    review_id: int | None = None,
    review_url: str | None = None,
    reviewer: str | None = None,
    error: str | None = None,
    duration_ms: int | None = None,
) -> None:
    if status in ("approved", "already_approved"):
        log.info(
            "[gh %s] %s review=%s reviewer=%s %sms url=%s",
            request_id, status.upper(), review_id, reviewer or "?", duration_ms, review_url,
        )
    else:
        log.warning(
            "[gh %s] %s reason=%s http=%s %sms: %s",
            request_id, status.upper(), reason or "-", http_status or "-", duration_ms, error,
        )
