"""Server-rendered admin dashboard for the to-do bot.

One endpoint, no JavaScript, no external assets — it has to work on Render's free
tier from the same container as the bot. Auth is the existing TODO_API_KEY, passed
as a query param because a browser cannot set a custom header by hand; the key is
therefore visible in the URL bar and in any proxy logs, which is fine for a personal
admin page but is why it is never linked from anywhere public.

Shows who is using the bot and how much they use it. Cost is deliberately absent —
the Groq rates in config are estimates and were not what this page is for.

All counts come from two aggregations rather than per-user queries, so the page
stays at a fixed number of round trips however long the user list gets.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from todo_bot import db
from todo_bot.names import display_name

_CSS = """
:root{color-scheme:light dark;--bg:#fbfbfa;--fg:#1a1a19;--muted:#6b6b66;--line:#e4e4e0;
--card:#fff;--warn:#a8541f;--dim:#9b9b95}
@media(prefers-color-scheme:dark){:root{--bg:#161615;--fg:#e8e8e4;--muted:#9a9a94;
--line:#2c2c2a;--card:#1e1e1c;--warn:#d99a5e;--dim:#6e6e69}}
*{box-sizing:border-box}
body{margin:0;padding:24px 16px;background:var(--bg);color:var(--fg);
font:14px/1.5 ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.wrap{max-width:1000px;margin:0 auto}
h1{font-size:19px;margin:0 0 2px;letter-spacing:-.01em}
.sub{color:var(--muted);font-size:13px;margin-bottom:20px}
.row{display:flex;flex-wrap:wrap;gap:12px;margin-bottom:22px}
.stat{flex:1 1 140px;background:var(--card);border:1px solid var(--line);
border-radius:8px;padding:12px 14px}
.stat .n{font-size:23px;font-weight:600;letter-spacing:-.02em}
.stat .l{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.05em}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;overflow:hidden}
.card h2{font-size:12px;margin:0;padding:11px 14px;border-bottom:1px solid var(--line);
color:var(--muted);text-transform:uppercase;letter-spacing:.05em;font-weight:600}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:9px 14px;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--muted);font-weight:600;font-size:12px}
tr:last-child td{border-bottom:none}
td.num,th.num{text-align:right}
.who{font-weight:600}
.at{color:var(--muted);font-size:12px;font-weight:400}
.off{color:var(--warn)}
.zero{color:var(--dim)}
footer{color:var(--muted);font-size:12px;margin-top:18px}
"""


def _esc(v: Any) -> str:
    return (str(v).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


async def _task_counts() -> dict[int, dict[str, int]]:
    """{user_id: {"open": n, "done": n}} in one aggregation."""
    rows = await db.tasks_col().aggregate([
        {"$group": {"_id": {"u": "$user_id", "s": "$status"}, "n": {"$sum": 1}}}
    ]).to_list(length=None)
    out: dict[int, dict[str, int]] = {}
    for r in rows:
        uid = r["_id"]["u"]
        out.setdefault(uid, {"open": 0, "done": 0})[r["_id"]["s"]] = r["n"]
    return out


async def _activity() -> dict[int, dict[str, Any]]:
    """Per-user usage: voice clips, LLM calls, audio seconds, last seen."""
    rows = await db.usage_col().aggregate([
        {"$group": {
            "_id": {"u": "$user_id", "k": "$kind"},
            "n": {"$sum": 1},
            "audio": {"$sum": {"$ifNull": ["$audio_seconds", 0]}},
            "last": {"$max": "$ts"},
        }}
    ]).to_list(length=None)
    out: dict[int, dict[str, Any]] = {}
    for r in rows:
        uid, kind = r["_id"]["u"], r["_id"]["k"]
        rec = out.setdefault(uid, {"llm": 0, "voice": 0, "audio": 0.0, "last": None})
        if kind == "transcription":
            rec["voice"] += r["n"]
            rec["audio"] += r.get("audio") or 0.0
        else:
            rec["llm"] += r["n"]
        last = r.get("last")
        if last is not None and (rec["last"] is None or last > rec["last"]):
            rec["last"] = last
    return out


async def _habit_counts() -> dict[int, dict[str, int]]:
    """{user_id: {"habits": n, "checkins": n, "today": n}} in two aggregations."""
    out: dict[int, dict[str, int]] = {}
    rows = await db.habits_col().aggregate([
        {"$match": {"archived": {"$ne": True}}},
        {"$group": {"_id": "$user_id", "n": {"$sum": 1}}},
    ]).to_list(length=None)
    for r in rows:
        out.setdefault(r["_id"], {})["habits"] = r["n"]

    today = datetime.now(timezone.utc).date().isoformat()
    rows = await db.habit_logs_col().aggregate([
        {"$group": {
            "_id": "$user_id",
            "n": {"$sum": 1},
            "today": {"$sum": {"$cond": [{"$eq": ["$date", today]}, 1, 0]}},
        }},
    ]).to_list(length=None)
    for r in rows:
        rec = out.setdefault(r["_id"], {})
        rec["checkins"] = r["n"]
        rec["today"] = r.get("today", 0)
    return out


def _date(v: Any) -> str:
    return v.strftime("%Y-%m-%d") if hasattr(v, "strftime") else "—"


def _ago(v: Any, now: datetime) -> str:
    """Coarse relative time — precision beyond 'which day' is noise here."""
    if not hasattr(v, "timestamp"):
        return "—"
    if v.tzinfo is None:
        v = v.replace(tzinfo=timezone.utc)
    days = (now - v).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 30:
        return f"{days}d ago"
    return _date(v)


def _n(v: int | float, suffix: str = "") -> str:
    if not v:
        return "<span class='zero'>—</span>"
    if isinstance(v, float):
        return f"{v:,.0f}{suffix}"
    return f"{v:,}{suffix}"


async def render() -> str:
    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)

    users = await db.users_col().find({}).sort("created_at", -1).to_list(length=None)
    counts = await _task_counts()
    activity = await _activity()
    habits = await _habit_counts()

    total_open = sum(c.get("open", 0) for c in counts.values())
    total_done = sum(c.get("done", 0) for c in counts.values())
    total_voice = sum(a["voice"] for a in activity.values())
    total_llm = sum(a["llm"] for a in activity.values())
    total_habits = sum(h.get("habits", 0) for h in habits.values())
    total_checkins = sum(h.get("checkins", 0) for h in habits.values())

    def _recent(dt: Any) -> bool:
        if not hasattr(dt, "timestamp"):
            return False
        d = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
        return d >= week_ago

    new_week = sum(1 for u in users if _recent(u.get("created_at")))
    active_week = sum(1 for a in activity.values() if _recent(a.get("last")))

    rows = []
    for u in users:
        uid = u["_id"]
        c = counts.get(uid, {})
        a = activity.get(uid, {"llm": 0, "voice": 0, "audio": 0.0, "last": None})
        h = habits.get(uid, {})
        at = u.get("username")
        handle = f"<br><span class='at'>@{_esc(at)}</span>" if at else ""
        rem = ('<span class="off">off</span>'
               if u.get("reminders_enabled", True) is False else "on")
        rows.append(
            f"<tr><td><span class='who'>{_esc(display_name(u))}</span>{handle}</td>"
            f"<td class='at'>{uid}</td>"
            f"<td>{_date(u.get('created_at'))}</td>"
            f"<td>{_ago(a.get('last'), now)}</td>"
            f"<td>{_esc(u.get('tz') or '—')}</td>"
            f"<td>{rem}</td>"
            f"<td class='num'>{_n(c.get('open', 0))}</td>"
            f"<td class='num'>{_n(c.get('done', 0))}</td>"
            f"<td class='num'>{_n(a['voice'])}</td>"
            f"<td class='num'>{_n(round(a['audio'] / 60), 'm') if a['audio'] else _n(0)}</td>"
            f"<td class='num'>{_n(a['llm'])}</td>"
            f"<td class='num'>{_n(h.get('habits', 0))}</td>"
            f"<td class='num'>{_n(h.get('checkins', 0))}</td></tr>"
        )
    if not rows:
        rows.append("<tr><td colspan='13' class='zero'>No users yet.</td></tr>")

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>To-do bot admin</title><style>{_CSS}</style></head>
<body><div class="wrap">
<h1>Voice to-do bot</h1>
<div class="sub">{_esc(now.strftime('%Y-%m-%d %H:%M'))} UTC</div>

<div class="row">
  <div class="stat"><div class="n">{len(users)}</div><div class="l">Users</div></div>
  <div class="stat"><div class="n">{new_week}</div><div class="l">New this week</div></div>
  <div class="stat"><div class="n">{active_week}</div><div class="l">Active this week</div></div>
  <div class="stat"><div class="n">{total_open:,}</div><div class="l">Open tasks</div></div>
  <div class="stat"><div class="n">{total_done:,}</div><div class="l">Completed</div></div>
  <div class="stat"><div class="n">{total_voice:,}</div><div class="l">Voice notes</div></div>
  <div class="stat"><div class="n">{total_llm:,}</div><div class="l">Instructions parsed</div></div>
  <div class="stat"><div class="n">{total_habits:,}</div><div class="l">Habits tracked</div></div>
  <div class="stat"><div class="n">{total_checkins:,}</div><div class="l">Check-ins</div></div>
</div>

<div class="card"><h2>Users</h2><div class="scroll"><table>
<thead><tr><th>Name</th><th>ID</th><th>Joined</th><th>Last active</th>
<th>Timezone</th><th>Reminders</th>
<th class="num">Open</th><th class="num">Done</th>
<th class="num">Voice</th><th class="num">Audio</th><th class="num">Parsed</th>
<th class="num">Habits</th><th class="num">Check-ins</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></div>

<footer>&ldquo;Parsed&rdquo; counts LLM intent calls; &ldquo;Voice&rdquo; counts transcribed clips.
Check-ins are all-time habit ticks.
Last active is derived from usage, so a user who has only ever typed a command that
needed no model call will show no activity.</footer>
</div></body></html>"""
