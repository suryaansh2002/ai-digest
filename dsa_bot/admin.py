"""Password-protected admin dashboard, served by the app itself.

A single dark-themed page at ``/admin`` showing a leaderboard, per-user progress and
top-level stats. Read-only. Access is gated by a static ``ADMIN_PASSWORD`` (env): a
login form sets a signed, HttpOnly session cookie (HMAC of the password — no new deps).

The data builder and the HTML renderers are kept as plain functions so they can be
unit-tested without spinning up the HTTP server.
"""
from __future__ import annotations

import hashlib
import hmac
import html
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from motor.motor_asyncio import AsyncIOMotorDatabase

from . import db as dbmod
from . import stats as stats_mod
from .config import SGT, get_settings, now_sgt, sgt_date, today_str

router = APIRouter(prefix="/admin", tags=["admin"])

COOKIE = "dsa_admin"
_COOKIE_MAX_AGE = 7 * 24 * 3600  # 7 days


# --- auth (static password -> signed cookie) ---

def session_token(password: str) -> str:
    """Deterministic, unguessable-without-the-password session value."""
    return hmac.new(password.encode(), b"dsa-admin-session-v1", hashlib.sha256).hexdigest()


def verify_session(cookie_value: str | None, password: str) -> bool:
    if not password or not cookie_value:
        return False
    return hmac.compare_digest(cookie_value, session_token(password))


def _authed(request: Request) -> bool:
    return verify_session(request.cookies.get(COOKIE), get_settings().admin_password)


# --- data ---

def _fmt_dt(dt: datetime | None) -> str:
    if not dt:
        return "—"
    try:
        return dt.astimezone(SGT).strftime("%b %d, %H:%M")
    except Exception:
        return "—"


def _fmt_date(dt: datetime | None) -> str:
    if not dt:
        return "—"
    try:
        return dt.astimezone(SGT).strftime("%Y-%m-%d")
    except Exception:
        return "—"


async def build_dashboard(db: AsyncIOMotorDatabase) -> dict[str, Any]:
    """Gather everything the page renders. Reuses the pure stats aggregators."""
    users = await dbmod.users(db).find({}).to_list(None)
    q_total = await dbmod.questions(db).count_documents({})
    q_s1 = await dbmod.questions(db).count_documents({"sheet": 1})
    q_s2 = await dbmod.questions(db).count_documents({"sheet": 2})
    total_completions = await dbmod.progress(db).count_documents({})
    today = today_str()

    rows: list[dict[str, Any]] = []
    agg_diff = {"Easy": 0, "Medium": 0, "Hard": 0, "Unknown": 0}
    completions_today = 0

    for u in users:
        s = await stats_mod.compute_user_stats(db, u["_id"])
        p = await stats_mod.compute_progress(db, u["_id"])
        progs = await dbmod.progress(db).find({"user_id": u["_id"]}).to_list(None)
        dates = [pr.get("completed_at") for pr in progs if pr.get("completed_at")]
        last_active = max(dates) if dates else None
        completions_today += sum(
            1 for d in dates if sgt_date(d).isoformat() == today
        )
        for k, v in s["by_difficulty"].items():
            agg_diff[k] = agg_diff.get(k, 0) + v
        rows.append(
            {
                "name": u.get("name") or "—",
                "username": u.get("username"),
                "user_id": u["_id"],
                "status": u.get("status") or "—",
                "total_done": s["total_done"],
                "streak": s["current_streak"],
                "sheet1_done": p["sheet1_done"],
                "sheet1_total": p["sheet1_total"],
                "sheet2_done": p["sheet2_done"],
                "sheet2_total": p["sheet2_total"],
                "completion_rate": s["daily_completion_rate"],
                "potd_solved": s["potd_solved"],
                "current_sheet": p["current_sheet"],
                "top_topics": list(s["by_topic"].items())[:4],
                "last_active": last_active,
            }
        )
    rows.sort(key=lambda r: (r["total_done"], r["streak"]), reverse=True)

    glob = await dbmod.daily_global(db).find_one({"date": today})
    today_set: dict[str, Any] | None = None
    if glob:
        recs = await dbmod.questions(db).find(
            {"_id": {"$in": glob.get("recommended", [])}}
        ).to_list(None)
        today_set = {"potd": glob.get("potd", {}), "recommended": recs}

    return {
        "generated_at": now_sgt().strftime("%Y-%m-%d %H:%M SGT"),
        "totals": {
            "users": len(users),
            "active": sum(1 for u in users if u.get("status") == "active"),
            "questions": q_total,
            "sheet1": q_s1,
            "sheet2": q_s2,
            "completions": total_completions,
            "completions_today": completions_today,
        },
        "leaderboard": rows,
        "difficulty": agg_diff,
        "today_set": today_set,
    }


async def build_user_detail(db: AsyncIOMotorDatabase, user_id: int) -> dict[str, Any] | None:
    """Everything the per-user page renders, or None if the user doesn't exist."""
    user = await dbmod.users(db).find_one({"_id": user_id})
    if not user:
        return None

    s = await stats_mod.compute_user_stats(db, user_id)
    p = await stats_mod.compute_progress(db, user_id)

    progs = await dbmod.progress(db).find({"user_id": user_id}).to_list(None)
    progs.sort(key=lambda pr: pr.get("completed_at") or datetime.min.replace(tzinfo=SGT), reverse=True)
    completed_set = {pr["question_id"] for pr in progs}
    qmap = {}
    if completed_set:
        for q in await dbmod.questions(db).find({"_id": {"$in": list(completed_set)}}).to_list(None):
            qmap[q["_id"]] = q
    completed = []
    for pr in progs:
        q = qmap.get(pr["question_id"])
        if not q:
            continue
        completed.append(
            {
                "title": q.get("title", "?"),
                "link": q.get("link", ""),
                "difficulty": q.get("difficulty", "Unknown"),
                "sheet": q.get("sheet"),
                "completed_at": pr.get("completed_at"),
                "via": pr.get("via", "—"),
            }
        )

    assignments = await dbmod.daily_assignments(db).find({"user_id": user_id}).to_list(None)
    assignments.sort(key=lambda a: a.get("date", ""), reverse=True)
    history = []
    for a in assignments:
        assigned, done = stats_mod.assignment_counts(a)
        history.append(
            {
                "date": a.get("date"),
                "assigned": assigned,
                "done": done,
                "potd_done": a.get("potd_done", False),
                "potd_title": a.get("potd", {}).get("title") or a.get("potd", {}).get("slug") or "POTD",
            }
        )

    # Backlog: questions broadcast to everyone but not yet completed by this user.
    used = await stats_mod.global_used_qids(db)
    backlog_ids = list(used - completed_set)
    backlog_s1 = backlog_s2 = 0
    if backlog_ids:
        for q in await dbmod.questions(db).find(
            {"_id": {"$in": backlog_ids}}, {"sheet": 1}
        ).to_list(None):
            if q.get("sheet") == 1:
                backlog_s1 += 1
            else:
                backlog_s2 += 1

    return {
        "generated_at": now_sgt().strftime("%Y-%m-%d %H:%M SGT"),
        "user": {
            "name": user.get("name") or "—",
            "username": user.get("username"),
            "user_id": user_id,
            "status": user.get("status") or "—",
            "created_at": user.get("created_at"),
        },
        "stats": s,
        "progress": p,
        "completed": completed,
        "history": history,
        "by_topic": list(s["by_topic"].items()),
        "backlog": {"sheet1": backlog_s1, "sheet2": backlog_s2, "total": backlog_s1 + backlog_s2},
    }


# --- rendering ---

_CSS = """
:root{--bg:#0b1020;--card:#161e36;--card2:#1b2542;--line:#26304f;--txt:#e7ecf6;
--muted:#8a96b4;--accent:#6d8bff;--accent2:#36d399;--easy:#36d399;--med:#fbbf24;
--hard:#f87171;--shadow:0 10px 30px rgba(0,0,0,.35)}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Inter,Helvetica,Arial,sans-serif;
background:radial-gradient(1100px 600px at 80% -10%,#1c2747,var(--bg)) fixed;color:var(--txt);min-height:100vh}
a{color:var(--accent);text-decoration:none}
.wrap{max-width:1120px;margin:0 auto;padding:28px 20px 60px}
header.top{display:flex;align-items:center;justify-content:space-between;margin-bottom:24px;gap:16px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:12px;font-weight:700;font-size:20px}
.brand .dot{width:13px;height:13px;border-radius:50%;background:linear-gradient(135deg,var(--accent),var(--accent2));box-shadow:0 0 18px var(--accent)}
.meta{color:var(--muted);font-size:13px}
.logout{color:var(--muted);border:1px solid var(--line);padding:7px 13px;border-radius:10px;font-size:13px}
.logout:hover{border-color:var(--accent);color:var(--txt)}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:18px}
.card,.panel{background:linear-gradient(180deg,var(--card2),var(--card));border:1px solid var(--line);
border-radius:16px;box-shadow:var(--shadow)}
.card{padding:18px}
.card .label{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.07em}
.card .value{font-size:30px;font-weight:700;margin-top:6px;line-height:1}
.card .sub{color:var(--muted);font-size:12px;margin-top:6px}
.grid{display:grid;grid-template-columns:1.7fr 1fr;gap:16px;margin-top:16px}
.panel{padding:18px}
.panel h2{margin:0 0 14px;font-size:13px;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:11px 8px;font-size:14px;border-bottom:1px solid var(--line);vertical-align:middle}
th{color:var(--muted);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.04em}
tr:last-child td{border-bottom:none}
.rank{font-weight:700;width:30px;color:var(--muted)}
.who{font-weight:600}
.uname{color:var(--muted);font-size:12px}
.num{font-variant-numeric:tabular-nums}
.big{font-weight:700;font-size:16px}
.streak{font-weight:700;color:var(--med)}
.bar{height:7px;border-radius:6px;background:#0e1530;overflow:hidden;margin-top:6px;width:120px}
.bar>span{display:block;height:100%;background:linear-gradient(90deg,var(--accent),var(--accent2))}
.cell-sub{color:var(--muted);font-size:11px;margin-top:3px}
.donutwrap{display:flex;align-items:center;gap:18px}
.donut{position:relative;width:140px;height:140px;border-radius:50%;display:grid;place-items:center;flex:0 0 auto}
.donut .hole{width:60%;height:60%;border-radius:50%;background:var(--card);display:grid;place-items:center;text-align:center}
.donut .hole b{font-size:22px}.donut .hole span{font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.legend{display:flex;flex-direction:column;gap:9px;flex:1}
.legend .row{display:flex;align-items:center;justify-content:space-between;font-size:13px}
.sw{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:9px;vertical-align:middle}
.today .q{padding:9px 0;border-bottom:1px solid var(--line);font-size:14px}
.today .q:last-child{border-bottom:none}
.today .potd{color:var(--med);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.04em}
.tag{font-size:11px;color:var(--muted)}
.empty{color:var(--muted);font-size:14px;padding:8px 0}
.foot{color:var(--muted);font-size:12px;text-align:center;margin-top:30px}
.who a{color:var(--txt)}.who a:hover{color:var(--accent)}
.pill{display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;background:#0e1530;border:1px solid var(--line);color:var(--muted)}
.pill.easy{color:var(--easy);border-color:rgba(54,211,153,.4)}
.pill.med{color:var(--med);border-color:rgba(251,191,36,.4)}
.pill.hard{color:var(--hard);border-color:rgba(248,113,113,.4)}
.backlink{color:var(--muted);font-size:13px}.backlink:hover{color:var(--txt)}
.uhead{font-size:24px;font-weight:700}
.uhead .uname{font-size:13px;color:var(--muted);font-weight:400;margin-left:4px}
.trow{display:flex;align-items:center;gap:12px;font-size:13px;margin:9px 0}
.trow .tname{width:140px;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:0 0 auto}
.tbar{flex:1;height:8px;border-radius:6px;background:#0e1530;overflow:hidden}
.tbar>span{display:block;height:100%;background:linear-gradient(90deg,var(--accent),var(--accent2))}
.tcount{color:var(--muted);width:28px;text-align:right;flex:0 0 auto}
.scroll{max-height:430px;overflow:auto}
.hpill{font-size:11px;color:var(--accent2)}.hpill.miss{color:var(--muted)}
.login{min-height:100vh;display:grid;place-items:center;padding:20px}
.logincard{background:linear-gradient(180deg,var(--card2),var(--card));border:1px solid var(--line);
border-radius:18px;box-shadow:var(--shadow);padding:30px;width:100%;max-width:360px}
.logincard input{width:100%;margin:16px 0;padding:13px 14px;border-radius:11px;border:1px solid var(--line);
background:#0e1530;color:var(--txt);font-size:15px}
.logincard input:focus{outline:none;border-color:var(--accent)}
.logincard button{width:100%;padding:13px;border:none;border-radius:11px;cursor:pointer;font-size:15px;font-weight:600;
color:#0b1020;background:linear-gradient(135deg,var(--accent),var(--accent2))}
.err{color:var(--hard);font-size:13px;margin-top:6px}
@media(max-width:860px){.cards{grid-template-columns:repeat(2,1fr)}.grid{grid-template-columns:1fr}.bar{width:90px}}
"""


def _page(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{html.escape(title)}</title><style>{_CSS}</style></head>"
        f"<body>{body}</body></html>"
    )


def render_login(error: str | None = None) -> str:
    err = f"<div class='err'>{html.escape(error)}</div>" if error else ""
    body = (
        "<div class='login'><form class='logincard' method='post' action='/admin/login'>"
        "<div class='brand'><span class='dot'></span> DSA Daily · Admin</div>"
        "<p class='meta'>Enter the admin password to continue.</p>"
        f"{err}"
        "<input type='password' name='password' placeholder='Admin password' autofocus required>"
        "<button type='submit'>Sign in &rarr;</button>"
        "</form></div>"
    )
    return _page("Admin · Sign in", body)


def _bar(done: int, total: int) -> str:
    pct = (done / total * 100) if total else 0
    return f"<div class='bar'><span style='width:{pct:.0f}%'></span></div>"


def _diff_pill(d: str | None) -> str:
    cls = {"Easy": "easy", "Medium": "med", "Hard": "hard"}.get(d or "", "")
    return f"<span class='pill {cls}'>{html.escape(d or '—')}</span>"


def _donut(diff: dict[str, int]) -> str:
    e, m, h = diff.get("Easy", 0), diff.get("Medium", 0), diff.get("Hard", 0)
    total = e + m + h + diff.get("Unknown", 0)
    if total == 0:
        grad = "#2a3358 0 100%"
    else:
        pe, pm, ph = e / total * 100, m / total * 100, h / total * 100
        c1, c2 = pe, pe + pm
        grad = (
            f"var(--easy) 0 {c1:.2f}%,var(--med) {c1:.2f}% {c2:.2f}%,"
            f"var(--hard) {c2:.2f}% {(c2 + ph):.2f}%,#2a3358 {(c2 + ph):.2f}% 100%"
        )
    legend = "".join(
        f"<div class='row'><span><span class='sw' style='background:var(--{var})'></span>{lbl}</span>"
        f"<span class='num'>{cnt}</span></div>"
        for lbl, var, cnt in (("Easy", "easy", e), ("Medium", "med", m), ("Hard", "hard", h))
    )
    return (
        "<div class='donutwrap'>"
        f"<div class='donut' style='background:conic-gradient({grad})'>"
        f"<div class='hole'><div><b>{total}</b><br><span>solved</span></div></div></div>"
        f"<div class='legend'>{legend}</div></div>"
    )


def _leaderboard_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "<tr><td colspan='6' class='empty'>No users registered yet.</td></tr>"
    medals = {0: "🥇", 1: "🥈", 2: "🥉"}
    out = []
    for i, r in enumerate(rows):
        rank = medals.get(i, str(i + 1))
        uname = f"@{html.escape(r['username'])}" if r.get("username") else f"id {r['user_id']}"
        topics = ", ".join(f"{html.escape(t)} {c}" for t, c in r.get("top_topics", [])) or "—"
        out.append(
            "<tr>"
            f"<td class='rank'>{rank}</td>"
            f"<td><div class='who'><a href='/admin/user/{r['user_id']}'>{html.escape(str(r['name']))}</a></div>"
            f"<div class='uname'>{uname}</div></td>"
            f"<td><span class='big num'>{r['total_done']}</span>"
            f"<div class='cell-sub'>POTD {r['potd_solved']} · {topics}</div></td>"
            f"<td><span class='streak'>🔥 {r['streak']}</span></td>"
            f"<td class='num'>{r['sheet1_done']}/{r['sheet1_total']}{_bar(r['sheet1_done'], r['sheet1_total'])}"
            f"<div class='cell-sub'>S2 {r['sheet2_done']}/{r['sheet2_total']} · on sheet {r['current_sheet']}</div></td>"
            f"<td><span class='num'>{r['completion_rate'] * 100:.0f}%</span>"
            f"<div class='cell-sub'>last {_fmt_dt(r['last_active'])}</div></td>"
            "</tr>"
        )
    return "".join(out)


def _today_panel(today_set: dict[str, Any] | None) -> str:
    if not today_set:
        return "<div class='empty'>No shared pick drawn yet today.</div>"
    potd = today_set.get("potd", {})
    parts = [
        "<div class='q'><span class='potd'>POTD</span><br>"
        f"<a href='{html.escape(potd.get('link') or '')}' target='_blank'>"
        f"{html.escape(potd.get('title') or potd.get('slug') or 'POTD')}</a> "
        f"<span class='tag'>({html.escape(potd.get('difficulty') or '—')})</span></div>"
    ]
    for q in today_set.get("recommended", []):
        parts.append(
            f"<div class='q'><a href='{html.escape(q.get('link') or '')}' target='_blank'>"
            f"{html.escape(q.get('title') or '?')}</a> "
            f"<span class='tag'>({html.escape(q.get('difficulty') or '—')})</span></div>"
        )
    return f"<div class='today'>{''.join(parts)}</div>"


def render_dashboard(data: dict[str, Any]) -> str:
    t = data["totals"]
    cards = (
        f"<div class='card'><div class='label'>Users</div><div class='value num'>{t['users']}</div>"
        f"<div class='sub'>{t['active']} active</div></div>"
        f"<div class='card'><div class='label'>Question bank</div><div class='value num'>{t['questions']}</div>"
        f"<div class='sub'>sheet 1: {t['sheet1']} · sheet 2: {t['sheet2']}</div></div>"
        f"<div class='card'><div class='label'>Total solved</div><div class='value num'>{t['completions']}</div>"
        f"<div class='sub'>across all users</div></div>"
        f"<div class='card'><div class='label'>Solved today</div><div class='value num'>{t['completions_today']}</div>"
        f"<div class='sub'>SGT day</div></div>"
    )
    body = (
        "<div class='wrap'>"
        "<header class='top'><div class='brand'><span class='dot'></span> DSA Daily · Admin</div>"
        f"<div style='display:flex;align-items:center;gap:14px'><span class='meta'>Updated {html.escape(data['generated_at'])}</span>"
        "<a class='logout' href='/admin/logout'>Sign out</a></div></header>"
        f"<div class='cards'>{cards}</div>"
        "<div class='grid'>"
        "<div class='panel'><h2>Leaderboard</h2><table>"
        "<tr><th></th><th>User</th><th>Solved</th><th>Streak</th><th>Sheet 1</th><th>Daily rate</th></tr>"
        f"{_leaderboard_rows(data['leaderboard'])}</table></div>"
        "<div>"
        f"<div class='panel'><h2>Difficulty mix</h2>{_donut(data['difficulty'])}</div>"
        f"<div class='panel' style='margin-top:16px'><h2>Today's shared set</h2>{_today_panel(data['today_set'])}</div>"
        "</div>"
        "</div>"
        "<div class='foot'>DSA Daily Bot · read-only admin · all times SGT</div>"
        "</div>"
    )
    return _page("DSA Daily · Admin", body)


def _topic_bars(topics: list[tuple[str, int]]) -> str:
    if not topics:
        return "<div class='empty'>No topics yet.</div>"
    top = topics[:12]
    mx = max(c for _, c in top) or 1
    return "".join(
        f"<div class='trow'><span class='tname'>{html.escape(t)}</span>"
        f"<div class='tbar'><span style='width:{c / mx * 100:.0f}%'></span></div>"
        f"<span class='tcount num'>{c}</span></div>"
        for t, c in top
    )


def _completed_table(completed: list[dict[str, Any]]) -> str:
    if not completed:
        return "<div class='empty'>Nothing solved yet.</div>"
    rows = "".join(
        f"<tr><td><a href='{html.escape(c['link'] or '')}' target='_blank'>{html.escape(c['title'])}</a>"
        f"<div class='cell-sub'>via {html.escape(str(c['via']))}</div></td>"
        f"<td>{_diff_pill(c['difficulty'])}</td>"
        f"<td class='num'>{('S1' if c['sheet'] == 1 else 'S2') if c['sheet'] else '—'}</td>"
        f"<td class='num'>{_fmt_dt(c['completed_at'])}</td></tr>"
        for c in completed
    )
    return (
        "<table><tr><th>Problem</th><th>Difficulty</th><th>Sheet</th><th>Solved</th></tr>"
        f"{rows}</table>"
    )


def _history_table(history: list[dict[str, Any]]) -> str:
    if not history:
        return "<div class='empty'>No daily sets yet.</div>"
    rows = ""
    for h in history:
        potd = (
            "<span class='hpill'>POTD ✓</span>" if h["potd_done"] else "<span class='hpill miss'>POTD ✗</span>"
        )
        rows += (
            f"<tr><td class='num'>{html.escape(str(h['date']))}</td>"
            f"<td class='num'>{h['done']}/{h['assigned']}{_bar(h['done'], h['assigned'])}</td>"
            f"<td>{potd}</td></tr>"
        )
    return f"<table><tr><th>Date</th><th>Completed</th><th>POTD</th></tr>{rows}</table>"


def render_user_detail(data: dict[str, Any]) -> str:
    u, s, p, b = data["user"], data["stats"], data["progress"], data["backlog"]
    uname = f"@{html.escape(u['username'])}" if u.get("username") else f"id {u['user_id']}"
    cards = (
        f"<div class='card'><div class='label'>Total solved</div><div class='value num'>{s['total_done']}</div>"
        f"<div class='sub'>POTD solved: {s['potd_solved']}</div></div>"
        f"<div class='card'><div class='label'>Streak</div><div class='value num'>🔥 {s['current_streak']}</div>"
        f"<div class='sub'>consecutive days</div></div>"
        f"<div class='card'><div class='label'>Sheet 1</div><div class='value num'>{p['sheet1_done']}/{p['sheet1_total']}</div>"
        f"{_bar(p['sheet1_done'], p['sheet1_total'])}</div>"
        f"<div class='card'><div class='label'>Daily rate</div><div class='value num'>{s['daily_completion_rate'] * 100:.0f}%</div>"
        f"<div class='sub'>on sheet {p['current_sheet']}</div></div>"
    )
    backlog = (
        f"<div class='empty'>No skipped questions — all caught up! 🎉</div>"
        if b["total"] == 0
        else (
            f"<div class='value num' style='font-size:26px'>{b['total']}</div>"
            f"<div class='sub'>still to do · sheet 1: {b['sheet1']} · sheet 2: {b['sheet2']}</div>"
        )
    )
    body = (
        "<div class='wrap'>"
        "<header class='top'><a class='backlink' href='/admin'>&larr; Back to dashboard</a>"
        "<a class='logout' href='/admin/logout'>Sign out</a></header>"
        f"<div class='uhead'>{html.escape(str(u['name']))}<span class='uname'>{uname} · "
        f"{html.escape(str(u['status']))} · joined {_fmt_date(u['created_at'])}</span></div>"
        f"<div class='cards'>{cards}</div>"
        "<div class='grid'>"
        "<div>"
        f"<div class='panel'><h2>Solved problems ({len(data['completed'])})</h2>"
        f"<div class='scroll'>{_completed_table(data['completed'])}</div></div>"
        f"<div class='panel' style='margin-top:16px'><h2>Daily history</h2>"
        f"<div class='scroll'>{_history_table(data['history'])}</div></div>"
        "</div>"
        "<div>"
        f"<div class='panel'><h2>Difficulty mix</h2>{_donut(s['by_difficulty'])}</div>"
        f"<div class='panel' style='margin-top:16px'><h2>Top topics</h2>{_topic_bars(data['by_topic'])}</div>"
        f"<div class='panel' style='margin-top:16px'><h2>Backlog</h2>{backlog}</div>"
        "</div>"
        "</div>"
        "<div class='foot'>DSA Daily Bot · read-only admin · all times SGT</div>"
        "</div>"
    )
    return _page(f"{u['name']} · DSA Daily Admin", body)


def render_not_found() -> str:
    body = (
        "<div class='wrap'><header class='top'><a class='backlink' href='/admin'>&larr; Back to dashboard</a></header>"
        "<div class='panel'><div class='empty'>User not found.</div></div></div>"
    )
    return _page("Not found · DSA Daily Admin", body)


# --- routes ---

@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def admin_home(request: Request):
    if not _authed(request):
        return RedirectResponse(url="/admin/login", status_code=303)
    data = await build_dashboard(dbmod.get_db())
    return HTMLResponse(render_dashboard(data))


@router.get("/user/{user_id}", response_class=HTMLResponse)
async def admin_user_detail(request: Request, user_id: int):
    if not _authed(request):
        return RedirectResponse(url="/admin/login", status_code=303)
    data = await build_user_detail(dbmod.get_db(), user_id)
    if data is None:
        return HTMLResponse(render_not_found(), status_code=404)
    return HTMLResponse(render_user_detail(data))


@router.get("/login", response_class=HTMLResponse)
async def admin_login_page(request: Request):
    if _authed(request):
        return RedirectResponse(url="/admin", status_code=303)
    return HTMLResponse(render_login())


@router.post("/login")
async def admin_login(request: Request):
    settings = get_settings()
    if not settings.admin_password:
        return HTMLResponse(
            render_login("Admin dashboard is not configured (ADMIN_PASSWORD is unset)."),
            status_code=503,
        )
    # Parse the urlencoded login form without depending on python-multipart.
    raw = (await request.body()).decode("utf-8", "ignore")
    password = (parse_qs(raw).get("password", [""])[0]).strip()
    if not hmac.compare_digest(password, settings.admin_password):
        return HTMLResponse(render_login("Incorrect password."), status_code=401)
    resp = RedirectResponse(url="/admin", status_code=303)
    resp.set_cookie(
        COOKIE,
        session_token(settings.admin_password),
        max_age=_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )
    return resp


@router.get("/logout")
async def admin_logout():
    resp = RedirectResponse(url="/admin/login", status_code=303)
    resp.delete_cookie(COOKIE)
    return resp
