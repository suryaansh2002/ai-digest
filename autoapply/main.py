"""FastAPI sub-app for autoapply — mounted at /autoapply in app/main.py,
alongside todo_bot (/todo) and gh_approver (/gh). Like todo_bot, this has no
lifespan of its own: Starlette doesn't run a mounted sub-app's lifespan, so
startup (`autoapply.db.connect()`) is driven from the parent app's lifespan —
see app/main.py's `_start_sibling_bots`.

Phase 4 status (see docs/decisions.md's "Planned: AutoApply merge" section): only the
read-mostly routers that depend purely on autoapply/db.py are mounted here so
far (analytics, applications). Bot control, config, knowledge_base, login,
portal_auth, profile, and resumes still need their core/bot dependencies
ported first (Phase 4b/5) before they can be added.
"""
from __future__ import annotations

from fastapi import FastAPI

from autoapply.routes import analytics, applications

app = FastAPI(title="AutoApply")

app.include_router(applications.router)
app.include_router(analytics.router)


@app.api_route("/api/health", methods=["GET", "HEAD"])
async def health():
    """Unauthenticated — matches the original Flask app's one exemption from
    its auth middleware (UptimeRobot/watchdog checks shouldn't need a token).
    Note this is DISTINCT from the parent app's own top-level /health that
    UptimeRobot is actually pointed at; this one is autoapply's own, for
    parity with the original tool and for a future in-process watchdog check
    scoped to just this sub-app."""
    return {"ok": True}
