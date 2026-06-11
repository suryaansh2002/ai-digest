"""Admin API + dashboard (T5) — operator tooling, NOT user-facing.

Read-only JSON over the accounts / messages / llm_usage / reports / digests collections, plus
actions (grant, comp, pause/resume, disable/enable, cancel, toggle billing, trigger a run) that
replace the retired Telegram admin commands. Everything is gated by an `X-Admin-Key` header
(`settings.admin_key`, falling back to `api_key`). The dashboard at `GET /admin/ui` is a single
self-contained HTML page (no external deps) that prompts for the key and calls this API.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import HTMLResponse

from app.config import settings

router = APIRouter(prefix="/admin", tags=["admin"])


def _auth(x_admin_key: str | None) -> None:
    key = settings.admin_key or settings.api_key
    if not key:
        raise HTTPException(status_code=503, detail="admin key not configured")
    if x_admin_key != key:
        raise HTTPException(status_code=401, detail="invalid admin key")


def _since(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


def _day_expr(field: str) -> dict:
    return {"$dateToString": {"format": "%Y-%m-%d", "date": f"${field}", "timezone": "UTC"}}


# --- overview / funnel -------------------------------------------------------
@router.get("/stats")
async def stats(x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.db import accounts
    from app.users.runtime_flags import current_flags

    async def c(q):
        return await accounts.count_documents(q)

    signups = [d async for d in accounts.aggregate([
        {"$match": {"created_at": {"$gte": _since(30)}}},
        {"$group": {"_id": _day_expr("created_at"), "n": {"$sum": 1}}},
        {"$sort": {"_id": 1}},
    ])]
    return {
        "accounts": await c({}),
        "active": await c({"status": "active"}),
        "onboarding": await c({"status": "onboarding"}),
        "paused": await c({"status": "paused"}),
        "canceled": await c({"status": "canceled"}),
        "paid": await c({"paid.active": True}),
        "comp": await c({"comp": True}),
        "disabled": await c({"disabled": True}),
        "editions": {"tech": await c({"editions": "tech"}),
                     "business": await c({"editions": "business"}),
                     "both": await c({"editions": {"$all": ["tech", "business"]}})},
        "funnel": {  # signed up -> finished onboarding -> active -> paid/comp
            "signed_up": await c({}),
            "active": await c({"status": "active"}),
            "entitled": await c({"$or": [{"paid.active": True}, {"comp": True}],
                                 "status": "active", "disabled": {"$ne": True}}),
        },
        "signups_by_day": signups,
        "flags": current_flags(),
    }


# --- runtime flags (live billing toggle) -------------------------------------
@router.get("/flags")
async def get_flags(x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.users.runtime_flags import current_flags
    return current_flags()


@router.post("/flags/billing")
async def set_billing(x_admin_key: str | None = Header(default=None),
                      value: str = Query(..., description="on | off | default")):
    """Toggle billing enforcement live (no redeploy). on/off set an override; default clears it
    (reverts to the env/config value)."""
    _auth(x_admin_key)
    from app.users.runtime_flags import current_flags, set_flag
    mapping = {"on": True, "off": False, "default": None}
    if value not in mapping:
        raise HTTPException(status_code=400, detail="value must be on | off | default")
    await set_flag("billing_enabled", mapping[value])
    return current_flags()


# --- users -------------------------------------------------------------------
@router.get("/users")
async def list_users(x_admin_key: str | None = Header(default=None),
                     q: str | None = Query(default=None),
                     status: str | None = Query(default=None),
                     limit: int = Query(default=200, ge=1, le=1000)):
    _auth(x_admin_key)
    from app.db import accounts
    query: dict = {}
    if status:
        query["status"] = status
    if q:
        query["$or"] = [{"email": {"$regex": q, "$options": "i"}},
                        {"telegram_username": {"$regex": q, "$options": "i"}}]
    cur = accounts.find(
        query, {"email": 1, "status": 1, "editions": 1, "paid": 1, "comp": 1, "disabled": 1,
                "telegram_username": 1, "created_at": 1},
    ).sort("created_at", -1).limit(limit)
    return [{"chat_id": d["_id"], **{k: v for k, v in d.items() if k != "_id"}} async for d in cur]


@router.get("/users/{chat_id}")
async def user_detail(chat_id: int, x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.db import accounts
    d = await accounts.find_one({"_id": chat_id})
    if not d:
        raise HTTPException(status_code=404, detail="no such account")
    d["chat_id"] = d.pop("_id")
    return d


@router.get("/users/{chat_id}/usage")
async def user_usage(chat_id: int, x_admin_key: str | None = Header(default=None),
                     days: int = Query(default=30, ge=1, le=365)):
    _auth(x_admin_key)
    from app.db import llm_usage
    rows = [d async for d in llm_usage.aggregate([
        {"$match": {"user": chat_id, "ts": {"$gte": _since(days)}}},
        {"$group": {"_id": "$task", "calls": {"$sum": 1},
                    "tokens": {"$sum": "$total_tokens"}, "cost": {"$sum": "$est_cost_usd"}}},
        {"$sort": {"cost": -1}},
    ])]
    return {"days": days, "by_task": rows,
            "total_cost_usd": round(sum(r["cost"] for r in rows), 6),
            "total_calls": sum(r["calls"] for r in rows)}


@router.get("/users/{chat_id}/messages")
async def user_messages(chat_id: int, x_admin_key: str | None = Header(default=None),
                        limit: int = Query(default=200, ge=1, le=1000)):
    _auth(x_admin_key)
    from app.db import messages
    cur = messages.find({"chat_id": chat_id}, {"_id": 0}).sort("ts", 1).limit(limit)
    return [d async for d in cur]


# --- usage / cost ------------------------------------------------------------
@router.get("/usage")
async def usage(x_admin_key: str | None = Header(default=None),
                days: int = Query(default=30, ge=1, le=365)):
    _auth(x_admin_key)
    from app.db import accounts, llm_usage
    from app.digest.pipeline import usage_summary
    summary = await usage_summary(days)

    by_day = [d async for d in llm_usage.aggregate([
        {"$match": {"ts": {"$gte": _since(days)}}},
        {"$group": {"_id": _day_expr("ts"), "cost": {"$sum": "$est_cost_usd"}}},
        {"$sort": {"_id": 1}},
    ])]
    top = [d async for d in llm_usage.aggregate([
        {"$match": {"ts": {"$gte": _since(days)}, "user": {"$ne": None}}},
        {"$group": {"_id": "$user", "calls": {"$sum": 1}, "cost": {"$sum": "$est_cost_usd"}}},
        {"$sort": {"cost": -1}}, {"$limit": 20},
    ])]
    ids = [t["_id"] for t in top]
    emails = {a["_id"]: a.get("email") async for a in
              accounts.find({"_id": {"$in": ids}}, {"email": 1})}
    for t in top:
        t["email"] = emails.get(t["_id"])
        t["cost"] = round(t["cost"], 6)
    summary["by_day"] = by_day
    summary["top_users"] = top
    return summary


# --- engagement --------------------------------------------------------------
@router.get("/engagement")
async def engagement(x_admin_key: str | None = Header(default=None),
                     days: int = Query(default=30, ge=1, le=365)):
    _auth(x_admin_key)
    from app.db import messages
    by_day = [d async for d in messages.aggregate([
        {"$match": {"ts": {"$gte": _since(days)}, "direction": "in"}},
        {"$group": {"_id": _day_expr("ts"), "n": {"$sum": 1}}},
        {"$sort": {"_id": 1}},
    ])]
    top_cmds = [d async for d in messages.aggregate([
        {"$match": {"ts": {"$gte": _since(days)}, "kind": "command"}},
        {"$group": {"_id": {"$arrayElemAt": [{"$split": ["$text", " "]}, 0]}, "n": {"$sum": 1}}},
        {"$sort": {"n": -1}}, {"$limit": 12},
    ])]
    active = await messages.distinct("chat_id", {"ts": {"$gte": _since(days)}, "direction": "in"})
    return {"days": days, "messages_by_day": by_day, "top_commands": top_cmds,
            "active_chats": len(active), "total_inbound": sum(d["n"] for d in by_day)}


# --- delivery health ---------------------------------------------------------
@router.get("/delivery")
async def delivery(x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.db import digests, digests_business, reports

    async def recent(coll, edition):
        return [{"edition": edition, "date": d["_id"],
                 "kept": (d.get("stats") or {}).get("kept"),
                 "delivered": d.get("delivered")}
                async for d in coll.find({}, {"stats": 1, "delivered": 1}).sort("_id", -1).limit(10)]

    weekly_total = await reports.count_documents({})
    weekly_delivered = await reports.count_documents({"delivered": True})
    weekly_held = await reports.count_documents({"delivered": {"$ne": True}, "qa.passed": False})
    return {
        "weekly": {"total": weekly_total, "delivered": weekly_delivered, "held": weekly_held},
        "recent_digests": (await recent(digests, "tech")) + (await recent(digests_business, "business")),
    }


@router.get("/reports")
async def list_reports(x_admin_key: str | None = Header(default=None),
                       limit: int = Query(default=50, ge=1, le=200)):
    _auth(x_admin_key)
    from app.db import reports
    cur = reports.find({}, {"pdf": 0, "body": 0}).sort("week_end", -1).limit(limit)
    return [d async for d in cur]


@router.post("/reports/{report_id}/send")
async def send_report(report_id: str, x_admin_key: str | None = Header(default=None)):
    """Force-send a (e.g. QA-held) report's stored PDF to its recipient — Telegram + email."""
    _auth(x_admin_key)
    from app.bot import telegram
    from app.db import reports
    from app.mailer import send_email
    from app.reports.weekly import WeeklyReport, render_weekly_email_cover
    d = await reports.find_one({"_id": report_id})
    if not d:
        raise HTTPException(status_code=404, detail="no such report")
    pdf = d.get("pdf")
    if not pdf:
        raise HTTPException(status_code=400, detail="report has no rendered PDF")
    week_end = d.get("week_end", "")
    fn = f"ai-weekly-{week_end}.pdf"
    delivered: list[str] = []
    if d.get("recipient_chat_id"):
        if await telegram.send_document(bytes(pdf), fn, caption=f"Your weekly briefing — {week_end}",
                                        chat_id=d["recipient_chat_id"]):
            delivered.append("telegram")
    if d.get("recipient_email"):
        rep = WeeklyReport(profile_key=d.get("profile_key", "custom"), body=d.get("body", ""),
                           cited=d.get("cited", []), items=[], model=d.get("model", ""),
                           profile=d.get("profile", {}))
        if await send_email(d["recipient_email"], f"Your Week in AI — {week_end}",
                            render_weekly_email_cover(rep), attachments=[(fn, bytes(pdf), "pdf")]):
            delivered.append("email")
    await reports.update_one({"_id": report_id}, {"$set": {"delivered": True}})
    return {"ok": True, "report_id": report_id, "delivered": delivered}


# --- per-user actions --------------------------------------------------------
async def _act(chat_id: int, coro):
    acct = await coro
    if not acct:
        raise HTTPException(status_code=404, detail="no such account")
    acct["chat_id"] = acct.pop("_id")
    return acct


@router.post("/users/{chat_id}/grant")
async def grant(chat_id: int, x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.users.accounts import set_paid
    return await _act(chat_id, set_paid(chat_id, True))


@router.post("/users/{chat_id}/cancel")
async def cancel(chat_id: int, x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.users.accounts import set_status
    return await _act(chat_id, set_status(chat_id, "canceled"))


@router.post("/users/{chat_id}/pause")
async def pause(chat_id: int, x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.users.accounts import set_status
    return await _act(chat_id, set_status(chat_id, "paused"))


@router.post("/users/{chat_id}/resume")
async def resume(chat_id: int, x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.users.accounts import set_status
    return await _act(chat_id, set_status(chat_id, "active"))


@router.post("/users/{chat_id}/comp")
async def comp(chat_id: int, x_admin_key: str | None = Header(default=None),
               value: bool = Query(default=True), note: str | None = Query(default=None)):
    """Mark/unmark an account as comp (bypasses billing) — internal/friend accounts."""
    _auth(x_admin_key)
    from app.users.accounts import set_comp
    return await _act(chat_id, set_comp(chat_id, value, note))


@router.post("/users/{chat_id}/disable")
async def disable(chat_id: int, x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.users.accounts import set_disabled
    return await _act(chat_id, set_disabled(chat_id, True))


@router.post("/users/{chat_id}/enable")
async def enable(chat_id: int, x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.users.accounts import set_disabled
    return await _act(chat_id, set_disabled(chat_id, False))


@router.get("/payments")
async def list_payments(x_admin_key: str | None = Header(default=None),
                        limit: int = Query(default=50, ge=1, le=200)):
    _auth(x_admin_key)
    from app.users import payments

    def fmt(p):
        return {"id": str(p["_id"]), "chat_id": p.get("chat_id"), "handle": p.get("handle"),
                "email": p.get("email"),
                "amount": p.get("amount") if p.get("amount") is not None else "",
                "currency": p.get("currency"), "provider": p.get("provider"),
                "status": p.get("status"), "link_sent_at": p.get("link_sent_at"),
                "paid_at": p.get("paid_at")}
    return {"pending": [fmt(p) for p in await payments.list_by_status("pending", 100)],
            "recent": [fmt(p) for p in await payments.recent(limit)]}


@router.post("/payments/{pid}/activate")
async def activate_payment_ep(pid: str, x_admin_key: str | None = Header(default=None)):
    """Confirm a payment (same effect as the admin-chat Activate button: sets paid + DMs the user)."""
    _auth(x_admin_key)
    from app.bot.telegram import activate_payment
    acct = await activate_payment(pid)
    if acct is None:
        raise HTTPException(status_code=400, detail="payment not found or already handled")
    acct["chat_id"] = acct.pop("_id")
    return acct


@router.post("/payments/{pid}/cancel")
async def cancel_payment_ep(pid: str, x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.users import payments
    p = await payments.set_status(pid, "canceled")
    if not p:
        raise HTTPException(status_code=404, detail="no such payment")
    return {"ok": True, "id": pid, "status": "canceled"}


@router.post("/test-pay")
async def test_pay(x_admin_key: str | None = Header(default=None),
                   chat_id: int | None = Query(default=None)):
    """DM a real pay prompt (QR + [I've paid]) to a chat — defaults to the admin chat — so you can
    walk the whole pay → Activate loop on your own account (no second Telegram needed). Works
    regardless of billing_enabled. Tap I've paid → you get the PENDING alert → tap Activate."""
    _auth(x_admin_key)
    from app.bot import onboarding
    from app.users import accounts
    cid = chat_id or (int(settings.telegram_chat_id) if settings.telegram_chat_id else None)
    if not cid:
        raise HTTPException(status_code=400, detail="no chat_id (set TELEGRAM_CHAT_ID or pass ?chat_id=)")
    acct = await accounts.ensure_account(cid)   # so a later Activate has an account to update
    await onboarding.prompt_pay_region(cid, acct, intro="🧪 <b>TEST</b> — choose a region to see the pay prompt.")
    return {"ok": True, "chat_id": cid}


@router.post("/run")
async def run_now(x_admin_key: str | None = Header(default=None),
                  edition: str = Query(default="tech"),
                  preview: bool = Query(default=False)):
    """Trigger a run now. edition: tech | business | weekly | renewals. preview=True is admin-only
    (no broadcast / no writes); preview=False BROADCASTS to subscribers."""
    _auth(x_admin_key)
    if edition == "business":
        from app.digest.pipeline_business import run_pipeline
        return await run_pipeline(preview=preview)
    if edition == "weekly":
        from app.reports.weekly_run import run_weekly_business
        return await run_weekly_business(preview=preview)
    if edition == "renewals":
        from app.users.renewals import run_renewals
        return await run_renewals(preview=preview)
    from app.digest.pipeline import run_pipeline
    return await run_pipeline(preview=preview)


@router.get("/fetch-test")
async def fetch_test(x_admin_key: str | None = Header(default=None),
                     source: str = Query(..., description="source name as in sources*.yaml")):
    """Probe ONE configured source's fetch from THIS host — read-only (fetches, counts, times; no DB
    writes, no delivery). Lets the operator tell a genuinely dead feed from a host-level outbound
    block (e.g. Render): run it on prod and compare to local. Matches by name across both editions'
    source files."""
    _auth(x_admin_key)
    import time
    import yaml

    from app.config import CONFIG_DIR
    from app.digest.sources import fetch_rss, fetch_scrape

    found = kind = None
    for fn in ("sources.yaml", "sources_business.yaml"):
        p = CONFIG_DIR / fn
        if not p.exists():
            continue
        cfg = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        for e in cfg.get("scrape") or []:
            if e.get("name", "").lower() == source.lower():
                found, kind = e, "scrape"
                break
        for e in (cfg.get("rss") or []) if not found else []:
            if e.get("name", "").lower() == source.lower():
                found, kind = e, "rss"
                break
        if found:
            break
    if not found:
        raise HTTPException(status_code=404, detail=f"source {source!r} not found in sources*.yaml")

    t0 = time.monotonic()
    err = None
    try:
        if kind == "scrape":
            items = await fetch_scrape(name=found["name"], listing_url=found["url"],
                                       link_pattern=found["pattern"], base_url=found["base"],
                                       limit=found.get("limit", 10))
        else:
            items = await fetch_rss(found["url"], found["name"])
    except Exception as e:  # noqa: BLE001 - report the failure, don't 500
        items, err = [], str(e)
    return {
        "source": found["name"], "kind": kind, "url": found["url"],
        "count": len(items), "seconds": round(time.monotonic() - t0, 1), "error": err,
        "sample": [{"title": i.get("title"), "published": str(i.get("published"))}
                   for i in items[:3]],
    }


@router.get("/ui", response_class=HTMLResponse)
async def dashboard():
    return HTMLResponse(_DASHBOARD_HTML)


_DASHBOARD_HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>AI Digest · Admin</title>
<style>
:root{--bg:#0b0d12;--panel:#12151d;--panel2:#171b25;--line:#232838;--txt:#e8eaf0;--mut:#8b91a4;
--ac:#6d5efc;--ac2:#8b7cff;--ok:#1f8a55;--warn:#b8852a;--bad:#c0473f}
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
background:var(--bg);color:var(--txt);font-size:13.5px}
.app{display:flex;min-height:100vh}
.side{width:208px;background:var(--panel);border-right:1px solid var(--line);padding:16px 12px;position:sticky;top:0;height:100vh}
.brand{font-weight:800;letter-spacing:.5px;color:var(--ac2);font-size:14px;margin:2px 8px 16px}
.nav a{display:block;padding:9px 12px;border-radius:8px;color:var(--mut);text-decoration:none;cursor:pointer;font-weight:600;margin-bottom:2px}
.nav a:hover{background:var(--panel2);color:var(--txt)}.nav a.on{background:var(--ac);color:#fff}
.main{flex:1;min-width:0;padding:22px 26px}
h2{margin:0 0 16px;font-size:19px;font-weight:700}h3{font-size:14px;color:var(--mut);margin:22px 0 10px;text-transform:uppercase;letter-spacing:.6px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(132px,1fr));gap:12px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px}
.card .k{color:var(--mut);font-size:11.5px;font-weight:600;text-transform:uppercase;letter-spacing:.5px}
.card .v{font-size:26px;font-weight:800;margin-top:5px}.card .v.s{font-size:20px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:16px}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);font-size:13px;vertical-align:middle}
th{color:var(--mut);font-weight:600;font-size:11.5px;text-transform:uppercase;letter-spacing:.4px;position:sticky;top:0;background:var(--panel)}
tr.row:hover{background:var(--panel2);cursor:pointer}
.pill{display:inline-block;font-size:11px;font-weight:700;padding:2px 8px;border-radius:20px;background:#2a3040;color:#cfd3e0}
.pill.active{background:rgba(31,138,85,.22);color:#5fd6a0}.pill.onboarding{background:rgba(184,133,42,.22);color:#e3b765}
.pill.paused{background:rgba(184,133,42,.18);color:#e3b765}.pill.canceled{background:rgba(192,71,63,.2);color:#f0928b}
.pill.comp{background:rgba(109,94,252,.25);color:#b3a9ff}.pill.disabled{background:rgba(192,71,63,.28);color:#f0928b}
.pill.yes{background:rgba(31,138,85,.22);color:#5fd6a0}.pill.no{background:#2a3040;color:#9aa0b2}
.bars{display:flex;align-items:flex-end;gap:3px;height:96px;padding-top:8px}
.bars .b{flex:1;background:linear-gradient(180deg,var(--ac2),var(--ac));border-radius:3px 3px 0 0;min-height:2px;position:relative}
.bars .b:hover::after{content:attr(data-t);position:absolute;bottom:100%;left:50%;transform:translateX(-50%);
background:#000;padding:2px 6px;border-radius:5px;font-size:10px;white-space:nowrap}
.barx{display:flex;gap:3px;margin-top:4px}.barx span{flex:1;text-align:center;color:var(--mut);font-size:9px;overflow:hidden}
button{background:var(--ac);color:#fff;border:0;border-radius:8px;padding:7px 12px;font-size:12.5px;font-weight:600;cursor:pointer;margin:0 7px 7px 0}
button:hover{background:var(--ac2)}button.g{background:var(--panel2);border:1px solid var(--line)}button.r{background:var(--bad)}button.w{background:var(--warn)}
input,select{background:var(--panel2);border:1px solid var(--line);color:var(--txt);border-radius:8px;padding:8px 10px;font-size:13px}
.drawer{position:fixed;top:0;right:0;width:min(520px,94vw);height:100vh;background:var(--panel);border-left:1px solid var(--line);
padding:20px;overflow:auto;box-shadow:-20px 0 40px rgba(0,0,0,.4);transform:translateX(100%);transition:.18s}
.drawer.open{transform:none}.x{float:right;cursor:pointer;color:var(--mut);font-size:20px}
pre{white-space:pre-wrap;word-break:break-word;background:var(--panel2);border:1px solid var(--line);border-radius:8px;padding:10px;font-size:12px;color:#cdd2e0}
.msg{padding:5px 0;border-bottom:1px solid var(--line);font-size:12px}.msg .in{color:#6fd1a6}.msg .out{color:var(--mut)}
.row2{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:10px 0}
.toggle{display:flex;gap:8px;align-items:center}.mut{color:var(--mut)}small{color:var(--mut)}
.kv{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;font-size:12.5px}.kv .mut{color:var(--mut)}
</style></head><body><div class="app">
<aside class="side"><div class="brand">◆ AI DIGEST</div><nav class="nav" id="nav">
<a data-t="overview" class="on">Overview</a><a data-t="users">Users</a><a data-t="usage">Usage &amp; cost</a>
<a data-t="engagement">Engagement</a><a data-t="delivery">Delivery</a><a data-t="payments">Payments</a>
<a data-t="reports">Reports</a><a data-t="settings">Settings</a></nav></aside>
<main class="main" id="main"></main></div>
<div class="drawer" id="drawer"></div>
<script>
let KEY=localStorage.getItem('adminKey')||'';
async function api(path,opts){const r=await fetch('/admin'+path,{...(opts||{}),headers:{'X-Admin-Key':KEY}});
 if(r.status===401||r.status===503){KEY=prompt('Admin key:')||'';localStorage.setItem('adminKey',KEY);return api(path,opts)}
 return r.json()}
const esc=s=>(s==null?'':s.toString()).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const $=id=>document.getElementById(id);const pill=(s,c)=>'<span class="pill '+(c||s)+'">'+esc(s)+'</span>';
const usd=n=>'$'+(n||0).toFixed(4);
function bars(data,key,lab){if(!data||!data.length)return '<small>No data.</small>';
 const mx=Math.max(...data.map(d=>d[key]),1);
 return '<div class="bars">'+data.map(d=>'<div class="b" style="height:'+(d[key]/mx*100)+'%" data-t="'+esc(d._id||d.label)+': '+d[key]+'"></div>').join('')
  +'</div><div class="barx">'+data.map(d=>'<span>'+esc((d._id||'').slice(5))+'</span>').join('')+'</div>';}
function card(k,v,s){return '<div class="card"><div class="k">'+k+'</div><div class="v'+(s?' s':'')+'">'+v+'</div></div>';}

let cur='overview';
document.querySelectorAll('#nav a').forEach(a=>a.onclick=()=>{cur=a.dataset.t;
 document.querySelectorAll('#nav a').forEach(x=>x.classList.toggle('on',x===a));render();});

async function render(){const m=$('main');m.innerHTML='<small>Loading…</small>';
 if(cur==='overview')return overview(m);if(cur==='users')return users(m);if(cur==='usage')return usage(m);
 if(cur==='engagement')return engagement(m);if(cur==='delivery')return delivery(m);
 if(cur==='payments')return paymentsTab(m);
 if(cur==='reports')return reports(m);if(cur==='settings')return settings(m);}

async function paymentsTab(m){const d=await api('/payments?limit=60');
 const row=p=>'<tr><td>'+esc(p.handle?('@'+p.handle):p.chat_id)+'<br><small>'+esc(p.email||'')+'</small></td>'
  +'<td>'+esc(p.currency)+' '+esc(p.amount)+'</td><td>'+pill(p.status,p.status==='active'?'yes':(p.status==='pending'?'onboarding':'no'))+'</td>'
  +'<td><small>'+esc((p.link_sent_at||'').toString().slice(0,16).replace('T',' '))+'</small></td>'
  +'<td>'+(p.status==='pending'?'<button onclick="payAct(\''+p.id+'\')">Activate</button><button class="r" onclick="payCancel(\''+p.id+'\')">Cancel</button>':'')+'</td></tr>';
 m.innerHTML='<h2>Payments</h2><div class="row2"><button class="g" onclick="testPay()">🧪 Send me a test pay prompt</button>'
  +'<small>DMs the pay prompt to the admin chat so you can walk pay → Activate solo.</small></div>'
  +'<h3>Pending ('+d.pending.length+')</h3><div class="panel" style="padding:0"><table>'
  +'<thead><tr><th>payer</th><th>amount</th><th>status</th><th>sent</th><th></th></tr></thead><tbody>'
  +(d.pending.map(row).join('')||'<tr><td colspan=5><small>No pending payments.</small></td></tr>')+'</tbody></table></div>'
  +'<h3>Recent</h3><div class="panel" style="padding:0"><table><thead><tr><th>payer</th><th>amount</th><th>status</th><th>sent</th><th></th></tr></thead><tbody>'
  +(d.recent.map(row).join('')||'<tr><td colspan=5><small>None.</small></td></tr>')+'</tbody></table></div>';}
async function payAct(id){if(!confirm('Activate this subscriber? They will be DMed and start receiving deliveries.'))return;
 const r=await api('/payments/'+id+'/activate',{method:'POST'});alert(r.detail?('Error: '+r.detail):'Activated '+(r.email||r.chat_id));paymentsTab($('main'));}
async function payCancel(id){if(!confirm('Cancel this payment?'))return;
 await api('/payments/'+id+'/cancel',{method:'POST'});paymentsTab($('main'));}
async function testPay(){const r=await api('/test-pay',{method:'POST'});
 alert(r.ok?('Test pay prompt sent to your Telegram (chat '+r.chat_id+'). In Telegram, tap the paid button, then Activate the PENDING alert.'):('Error: '+(r.detail||'failed')));}

async function overview(m){const s=await api('/stats');
 const f=s.funnel;
 m.innerHTML='<h2>Overview</h2><div class="cards">'
  +card('Accounts',s.accounts)+card('Active',s.active)+card('Onboarding',s.onboarding)
  +card('Paid',s.paid)+card('Comp',s.comp)+card('Disabled',s.disabled)
  +card('Tech',s.editions.tech,1)+card('Business',s.editions.business,1)+card('Both',s.editions.both,1)+'</div>'
  +'<h3>Funnel (signup → active → entitled)</h3><div class="panel"><div class="cards">'
  +card('Signed up',f.signed_up)+card('Active',f.active)+card('Entitled',f.entitled)+'</div></div>'
  +'<h3>Signups / day (30d)</h3><div class="panel">'+bars(s.signups_by_day,'n')+'</div>'
  +'<h3>Billing</h3><div class="panel">Enforcement: '+pill(s.flags.billing_enabled.effective?'ON':'OFF',s.flags.billing_enabled.effective?'active':'no')
  +' <small>(override: '+(s.flags.billing_enabled.override===null?'none, using config '+s.flags.billing_enabled.config_default:s.flags.billing_enabled.override)+')</small> — change in Settings</div>';}

async function users(m){
 m.innerHTML='<h2>Users</h2><div class="row2"><input id="q" placeholder="search email / username" oninput="udebounce()">'
  +'<select id="st" onchange="loadUsers()"><option value="">all statuses</option>'
  +['onboarding','active','paused','canceled'].map(s=>'<option>'+s+'</option>').join('')+'</select></div>'
  +'<div class="panel" style="padding:0"><table><thead><tr><th>email</th><th>status</th><th>editions</th><th>flags</th><th>created</th></tr></thead><tbody id="rows"></tbody></table></div>';
 loadUsers();}
let _ud;function udebounce(){clearTimeout(_ud);_ud=setTimeout(loadUsers,250);}
async function loadUsers(){const q=$('q')?$('q').value:'',st=$('st')?$('st').value:'';
 const us=await api('/users?limit=300'+(q?'&q='+encodeURIComponent(q):'')+(st?'&status='+st:''));
 $('rows').innerHTML=us.map(u=>{const fl=[];if(u.paid&&u.paid.active)fl.push(pill('paid','yes'));
  if(u.comp)fl.push(pill('comp'));if(u.disabled)fl.push(pill('disabled'));
  return '<tr class="row" onclick="drawer('+u.chat_id+')"><td>'+esc(u.email||'—')+'<br><small>'+esc(u.telegram_username||u.chat_id)+'</small></td><td>'
   +pill(u.status||'?')+'</td><td>'+esc((u.editions||[]).join(', ')||'—')+'</td><td>'+(fl.join(' ')||'—')+'</td><td><small>'
   +esc((u.created_at||'').toString().slice(0,10))+'</small></td></tr>';}).join('')||'<tr><td colspan=5><small>No users.</small></td></tr>';}

async function drawer(id){const d=$('drawer');d.classList.add('open');d.innerHTML='<small>Loading…</small>';
 const u=await api('/users/'+id);const us=await api('/users/'+id+'/usage');const mm=await api('/users/'+id+'/messages?limit=120');
 const paid=u.paid&&u.paid.active;
 d.innerHTML='<span class="x" onclick="$(\'drawer\').classList.remove(\'open\')">×</span>'
  +'<h2 style="font-size:16px">'+esc(u.email||'—')+'</h2><div class="row2">'+pill(u.status)
  +(paid?pill('paid','yes'):'')+(u.comp?pill('comp'):'')+(u.disabled?pill('disabled'):'')+'</div>'
  +'<div class="kv"><span class="mut">chat_id</span><span>'+id+'</span>'
  +'<span class="mut">username</span><span>'+esc(u.telegram_username||'—')+'</span>'
  +'<span class="mut">editions</span><span>'+esc((u.editions||[]).join(', ')||'—')+'</span>'
  +'<span class="mut">email verified</span><span>'+(u.email_verified?'yes':'no')+'</span>'
  +'<span class="mut">LLM cost ('+us.days+'d)</span><span>'+usd(us.total_cost_usd)+' · '+us.total_calls+' calls</span></div>'
  +'<h3>Actions</h3><div class="row2">'
  +(paid?'':'<button onclick="act('+id+',\'grant\')">Grant paid</button>')
  +(u.comp?'<button class="g" onclick="act('+id+',\'comp?value=false\')">Remove comp</button>'
          :'<button onclick="act('+id+',\'comp?value=true\')">Make comp</button>')
  +(u.status==='paused'?'<button onclick="act('+id+',\'resume\')">Resume</button>'
                       :'<button class="w" onclick="act('+id+',\'pause\')">Pause</button>')
  +(u.disabled?'<button onclick="act('+id+',\'enable\')">Enable</button>'
              :'<button class="r" onclick="act('+id+',\'disable\')">Disable (ban)</button>')
  +'<button class="r" onclick="act('+id+',\'cancel\')">Cancel</button></div>'
  +'<h3>Per-task cost</h3><pre>'+esc(us.by_task.map(t=>t._id+': '+t.calls+' · '+usd(t.cost)).join('\n')||'none')+'</pre>'
  +'<h3>Profile</h3><pre>'+esc(JSON.stringify(u.profile||{},null,1))+'</pre>'
  +'<h3>Transcript ('+mm.length+')</h3><div>'+mm.map(x=>'<div class="msg"><span class="'+x.direction+'">['+x.direction+'/'+esc(x.kind)+']</span> '+esc((x.text||'').slice(0,400))+'</div>').join('')+'</div>';}
async function act(id,what){await api('/users/'+id+'/'+what,{method:'POST'});drawer(id);if(cur==='users')loadUsers();}

async function usage(m){const u=await api('/usage?days=30');
 m.innerHTML='<h2>Usage &amp; cost (30d)</h2><div class="cards">'
  +card('Calls',u.total_calls)+card('Tokens',(u.total_tokens||0).toLocaleString(),1)+card('Est. cost',usd(u.total_cost_usd),1)+'</div>'
  +'<h3>Cost / day</h3><div class="panel">'+bars(u.by_day,'cost')+'</div>'
  +'<h3>Top users by cost</h3><div class="panel" style="padding:0"><table><thead><tr><th>user</th><th>calls</th><th>cost</th></tr></thead><tbody>'
  +(u.top_users.map(t=>'<tr class="row" onclick="drawer('+t._id+')"><td>'+esc(t.email||t._id)+'</td><td>'+t.calls+'</td><td>'+usd(t.cost)+'</td></tr>').join('')||'<tr><td colspan=3><small>No attributed usage yet.</small></td></tr>')+'</tbody></table></div>'
  +'<h3>By task</h3><pre>'+esc(u.by_task.map(d=>d._id+': '+d.calls+' · '+(d.tokens||0).toLocaleString()+' tok · '+usd(d.cost)).join('\n'))+'</pre>'
  +'<h3>By model</h3><pre>'+esc(u.by_model.map(d=>d._id+': '+usd(d.cost)).join('\n'))+'</pre>';}

async function engagement(m){const e=await api('/engagement?days=30');
 m.innerHTML='<h2>Engagement (30d)</h2><div class="cards">'+card('Active chats',e.active_chats)+card('Inbound msgs',e.total_inbound,1)+'</div>'
  +'<h3>Inbound messages / day</h3><div class="panel">'+bars(e.messages_by_day,'n')+'</div>'
  +'<h3>Top commands</h3><div class="panel" style="padding:0"><table><thead><tr><th>command</th><th>count</th></tr></thead><tbody>'
  +(e.top_commands.map(c=>'<tr><td>'+esc(c._id||'?')+'</td><td>'+c.n+'</td></tr>').join('')||'<tr><td colspan=2><small>None.</small></td></tr>')+'</tbody></table></div>';}

async function delivery(m){const d=await api('/delivery');
 m.innerHTML='<h2>Delivery</h2><div class="cards">'+card('Weekly sent',d.weekly.delivered)+card('Weekly held',d.weekly.held)+card('Weekly total',d.weekly.total,1)+'</div>'
  +'<h3>Recent digests</h3><div class="panel" style="padding:0"><table><thead><tr><th>edition</th><th>date</th><th>kept</th><th>delivered</th></tr></thead><tbody>'
  +d.recent_digests.map(r=>'<tr><td>'+esc(r.edition)+'</td><td>'+esc(r.date)+'</td><td>'+(r.kept??'—')+'</td><td>'+(r.delivered??'—')+'</td></tr>').join('')+'</tbody></table></div>'
  +'<div class="row2"><button class="g" onclick="run(\'weekly\',true)">Preview weekly</button><button class="g" onclick="run(\'tech\',true)">Preview tech</button>'
  +'<button class="r" onclick="run(\'tech\',false)">Run tech (broadcast)</button><button class="r" onclick="run(\'business\',false)">Run business</button></div><pre id="runout"></pre>';}
async function run(ed,prev){if(!prev&&!confirm('RUN + BROADCAST '+ed+' to all subscribers?'))return;
 $('runout').textContent='Running '+ed+(prev?' (preview)…':' (broadcast)…');
 const r=await api('/run?edition='+ed+'&preview='+prev,{method:'POST'});$('runout').textContent=JSON.stringify(r,null,1);}

async function reports(m){const rs=await api('/reports?limit=60');
 m.innerHTML='<h2>Weekly reports</h2><div class="panel" style="padding:0"><table><thead><tr><th>recipient</th><th>week</th><th>QA</th><th>delivered</th><th></th></tr></thead><tbody>'
  +(rs.map(r=>{const ok=r.qa&&r.qa.passed;return '<tr><td>'+esc(r.recipient)+'</td><td>'+esc(r.week_end)+'</td><td>'+pill(ok?'pass':'held',ok?'yes':'no')
   +'</td><td>'+(r.delivered?pill('yes'):pill('no'))+'</td><td>'+(!r.delivered?'<button onclick="sendrep(\''+r._id+'\')">Send</button>':'')+'</td></tr>';}).join('')||'<tr><td colspan=5><small>None yet.</small></td></tr>')+'</tbody></table></div>';}
async function sendrep(id){if(!confirm('Send this report to its recipient?'))return;
 const r=await api('/reports/'+encodeURIComponent(id)+'/send',{method:'POST'});alert('Sent: '+((r.delivered||[]).join(', ')||'nothing'));reports($('main'));}

async function settings(m){const f=(await api('/flags')).billing_enabled;
 m.innerHTML='<h2>Settings</h2><h3>Billing enforcement</h3><div class="panel">'
  +'<p>When <b>ON</b>, only paid (or comp) accounts receive deliveries. When <b>OFF</b>, completing onboarding is enough. '
  +'Comp accounts always bypass billing.</p><div class="row2">Effective: '+pill(f.effective?'ON':'OFF',f.effective?'active':'no')
  +'<small>override: '+(f.override===null?'none (config default = '+f.config_default+')':f.override)+'</small></div>'
  +'<div class="row2"><button onclick="bill(\'on\')">Turn ON</button><button class="w" onclick="bill(\'off\')">Turn OFF</button>'
  +'<button class="g" onclick="bill(\'default\')">Use config default</button></div></div>';}
async function bill(v){await api('/flags/billing?value='+v,{method:'POST'});settings($('main'));}

render();
</script></body></html>"""
