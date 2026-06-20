"""Command + callback_query handlers and the update dispatcher.

Holds the stateful glue: registering users, creating/reading daily assignments,
marking questions done (with POTD<->bank linkage), rendering messages, and routing
Telegram updates. Pure draw/stats logic lives in draw.py / stats.py.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from . import db as dbmod
from . import draw, leetcode
from . import telegram as tg
from . import stats as stats_mod
from .config import get_settings, today_str

COMMANDS = ("start", "today", "potd", "pending", "completed", "list", "stats", "progress", "help")

# --- light per-user rate limiting (instructions §Security) ---
_RATE_WINDOW = 10.0      # seconds
_RATE_MAX = 25           # actions per window per user
_rate_log: dict[int, list[float]] = {}


def _rate_ok(user_id: int) -> bool:
    now = time.monotonic()
    hits = [t for t in _rate_log.get(user_id, []) if now - t < _RATE_WINDOW]
    if len(hits) >= _RATE_MAX:
        _rate_log[user_id] = hits
        return False
    hits.append(now)
    _rate_log[user_id] = hits
    return True


# --- users ---

async def register_user(db: AsyncIOMotorDatabase, tg_user: dict[str, Any], chat_id: int) -> dict[str, Any]:
    uid = tg_user["id"]
    name = " ".join(filter(None, [tg_user.get("first_name"), tg_user.get("last_name")])) or None
    await dbmod.users(db).update_one(
        {"_id": uid},
        {
            "$set": {
                "chat_id": chat_id,
                "name": name,
                "username": tg_user.get("username"),
                "status": "active",
            },
            "$setOnInsert": {"created_at": datetime.now(timezone.utc)},
        },
        upsert=True,
    )
    return await dbmod.users(db).find_one({"_id": uid})


# --- pool helpers ---

async def _completed_qids(db: AsyncIOMotorDatabase, user_id: int) -> set:
    return {p["question_id"] async for p in dbmod.progress(db).find({"user_id": user_id}, {"question_id": 1})}


async def _global_open_by_sheet(db: AsyncIOMotorDatabase) -> tuple[list, list]:
    """Bank ids NOT yet used in any prior global daily, split by sheet.

    The daily pick is shared by all users, so the draw pool is global (independent
    of any one user's completions): a question is removed once it has been the
    recommendation on *some* day, giving a single forward march with no repeats.
    """
    used = await stats_mod.global_used_qids(db)
    cursor = dbmod.questions(db).find({"_id": {"$nin": list(used)}}, {"_id": 1, "sheet": 1})
    s1, s2 = [], []
    async for q in cursor:
        (s1 if q.get("sheet") == 1 else s2).append(q["_id"])
    return s1, s2


async def _user_backlog_by_sheet(
    db: AsyncIOMotorDatabase, completed: set, exclude: set
) -> tuple[list, list]:
    """A single user's *skipped* questions, split by sheet.

    These are questions that have already been broadcast as a shared daily (so
    handing them out individually doesn't pre-empt a future shared pick) but which
    this user has not yet completed. Used only to top up a day once the shared pool
    can no longer fill it — at which point each user works through their own backlog.
    """
    used = await stats_mod.global_used_qids(db)
    candidates = (used - completed) - exclude
    s1, s2 = [], []
    if candidates:
        async for q in dbmod.questions(db).find(
            {"_id": {"$in": list(candidates)}}, {"_id": 1, "sheet": 1}
        ):
            (s1 if q.get("sheet") == 1 else s2).append(q["_id"])
    return s1, s2


# --- global daily pick (shared by all users) ---

async def _resolve_potd_qid(db: AsyncIOMotorDatabase, slug: str | None) -> ObjectId | None:
    if not slug:
        return None
    match = await dbmod.questions(db).find_one({"leetcode_slug": slug}, {"_id": 1})
    return match["_id"] if match else None


def _potd_doc(potd: dict[str, Any], potd_qid: ObjectId | None) -> dict[str, Any]:
    return {
        "slug": potd.get("slug"),
        "title": potd.get("title"),
        "link": potd.get("link"),
        "difficulty": potd.get("difficulty", "Unknown"),
        "question_id": potd_qid,
    }


async def ensure_global_daily(
    db: AsyncIOMotorDatabase,
    potd: dict[str, Any],
    date: str | None = None,
) -> dict[str, Any]:
    """Return the single shared pick for ``date`` (default today SGT), drawing it
    once if absent. The first caller (a user's /today or the morning job) fixes the
    day's POTD + 2 bank questions for everyone.

    Self-heals a POTD that was frozen before LeetCode's daily rolled over (an eager
    pre-08:00 SGT /today captures *yesterday's* problem): when we now hold today's
    real POTD (``potd['date'] == date``), swap it in. Bank questions are left as-is."""
    date = date or today_str()
    existing = await dbmod.daily_global(db).find_one({"date": date})
    if existing:
        if (
            potd.get("date") == date
            and potd.get("slug")
            and existing.get("potd", {}).get("slug") != potd.get("slug")
        ):
            healed = _potd_doc(potd, await _resolve_potd_qid(db, potd.get("slug")))
            await dbmod.daily_global(db).update_one(
                {"_id": existing["_id"]}, {"$set": {"potd": healed}}
            )
            existing["potd"] = healed
        return existing

    potd_qid = await _resolve_potd_qid(db, potd.get("slug"))
    s1, s2 = await _global_open_by_sheet(db)
    chosen = draw.choose_daily(s1, s2, potd_qid, count=get_settings().daily_random_count)

    doc = {
        "date": date,
        "potd": _potd_doc(potd, potd_qid),
        "recommended": chosen,
        "created_at": datetime.now(timezone.utc),
    }
    try:
        res = await dbmod.daily_global(db).insert_one(doc)
        doc["_id"] = res.inserted_id
        return doc
    except DuplicateKeyError:
        # Concurrent create (e.g. two users' /today racing the morning job).
        return await dbmod.daily_global(db).find_one({"date": date})


# --- per-user assignment creation / read ---

async def ensure_assignment(
    db: AsyncIOMotorDatabase,
    user_id: int,
    potd: dict[str, Any],
    date: str | None = None,
) -> dict[str, Any]:
    """Return the user's assignment for ``date`` (default today SGT), creating it
    if absent. Idempotent: never recreates an existing day.

    Selection is shared-first: all users get the same POTD + bank questions from the
    global pick. Once the shared pool can no longer fill the day's ``count``, the
    remaining slots are topped up from *this user's* skipped questions (sheet-1
    first), so each user works through their own backlog individually."""
    date = date or today_str()
    # Resolve (and self-heal) the shared pick first, so an existing assignment can be
    # brought in line if today's POTD was corrected after it was created.
    glob = await ensure_global_daily(db, potd, date)

    existing = await dbmod.daily_assignments(db).find_one({"user_id": user_id, "date": date})
    if existing:
        await _sync_assignment_potd(db, existing, glob["potd"])
        return existing

    potd_qid = glob["potd"].get("question_id")
    chosen = list(glob.get("recommended", []))

    # A globally-picked question may already be done by this user (e.g. via POTD
    # linkage on an earlier day) — surface it as completed rather than redrawing.
    completed = await _completed_qids(db, user_id)

    # Shared pool exhausted (or short of the daily count): top up from this user's
    # own skipped questions, sheet-1 first. These repeat until the user completes them.
    count = get_settings().daily_random_count
    if len(chosen) < count:
        exclude = set(chosen)
        if potd_qid:
            exclude.add(potd_qid)
        b1, b2 = await _user_backlog_by_sheet(db, completed, exclude)
        chosen += draw.choose_daily(b1, b2, None, count=count - len(chosen))

    doc = {
        "user_id": user_id,
        "date": date,
        "potd": dict(glob["potd"]),
        "potd_done": bool(potd_qid and potd_qid in completed),
        "recommended": chosen,
        "recommended_done": [q for q in chosen if q in completed],
        "created_at": datetime.now(timezone.utc),
    }
    try:
        res = await dbmod.daily_assignments(db).insert_one(doc)
        doc["_id"] = res.inserted_id
        return doc
    except DuplicateKeyError:
        # Concurrent create (e.g. /today racing the morning job) — return the winner.
        return await dbmod.daily_assignments(db).find_one({"user_id": user_id, "date": date})


# --- completion + POTD<->bank linkage ---

async def _complete_question(db: AsyncIOMotorDatabase, user_id: int, qid: ObjectId, via: str) -> None:
    try:
        await dbmod.progress(db).insert_one(
            {
                "user_id": user_id,
                "question_id": qid,
                "completed_at": datetime.now(timezone.utc),
                "via": via,
            }
        )
    except DuplicateKeyError:
        pass  # already done — idempotent


async def _uncomplete_question(db: AsyncIOMotorDatabase, user_id: int, qid: ObjectId) -> None:
    """Remove a completion (undo). No-op if it wasn't completed — idempotent."""
    await dbmod.progress(db).delete_one({"user_id": user_id, "question_id": qid})


async def _sync_assignment_potd(
    db: AsyncIOMotorDatabase, assignment: dict[str, Any], new_potd: dict[str, Any]
) -> dict[str, Any]:
    """Bring an existing assignment's POTD in line with the shared pick (e.g. after a
    stale early-morning POTD was corrected). Bank questions are left untouched; the
    done-flag is recomputed against this user's completions for the new POTD."""
    if assignment.get("potd", {}).get("slug") == new_potd.get("slug"):
        return assignment
    new_qid = new_potd.get("question_id")
    completed = await _completed_qids(db, assignment["user_id"])
    assignment["potd"] = dict(new_potd)
    assignment["potd_done"] = bool(new_qid and new_qid in completed)
    await dbmod.daily_assignments(db).update_one(
        {"_id": assignment["_id"]},
        {"$set": {"potd": assignment["potd"], "potd_done": assignment["potd_done"]}},
    )
    return assignment


async def _sync_assignment_flags(db: AsyncIOMotorDatabase, assignment: dict[str, Any]) -> dict[str, Any]:
    """Recompute potd_done / recommended_done from current progress (+ linkage)."""
    user_id = assignment["user_id"]
    completed = await _completed_qids(db, user_id)
    potd_qid = assignment.get("potd", {}).get("question_id")
    potd_done = assignment.get("potd_done", False) or bool(potd_qid and potd_qid in completed)
    rec_done = [q for q in assignment.get("recommended", []) if q in completed]
    await dbmod.daily_assignments(db).update_one(
        {"_id": assignment["_id"]},
        {"$set": {"potd_done": potd_done, "recommended_done": rec_done}},
    )
    assignment["potd_done"] = potd_done
    assignment["recommended_done"] = rec_done
    return assignment


async def apply_completion(
    db: AsyncIOMotorDatabase,
    assignment: dict[str, Any],
    *,
    qid: ObjectId | None = None,
    potd: bool = False,
    via: str = "button",
) -> dict[str, Any]:
    """Mark a target done and re-sync the assignment. POTD<->bank linkage:
    completing the POTD also completes its bank question (and vice versa)."""
    user_id = assignment["user_id"]
    if potd:
        assignment["potd_done"] = True
        potd_qid = assignment.get("potd", {}).get("question_id")
        if potd_qid:
            await _complete_question(db, user_id, potd_qid, via="potd")
    elif qid is not None:
        await _complete_question(db, user_id, qid, via=via)
        # If this bank question IS the POTD, linkage marks the POTD done too.
        if assignment.get("potd", {}).get("question_id") == qid:
            assignment["potd_done"] = True
    return await _sync_assignment_flags(db, assignment)


async def apply_uncompletion(
    db: AsyncIOMotorDatabase,
    assignment: dict[str, Any],
    *,
    qid: ObjectId | None = None,
    potd: bool = False,
) -> dict[str, Any]:
    """Undo a completion and re-sync the assignment (mark-done in reverse).
    Mirrors the POTD<->bank linkage: undoing the POTD also reopens its bank twin
    (and vice versa). Idempotent — undoing something already open is harmless."""
    user_id = assignment["user_id"]
    potd_qid = assignment.get("potd", {}).get("question_id")
    if potd:
        assignment["potd_done"] = False
        if potd_qid:
            await _uncomplete_question(db, user_id, potd_qid)
    elif qid is not None:
        await _uncomplete_question(db, user_id, qid)
        # If this bank question IS the POTD, linkage reopens the POTD too.
        if potd_qid == qid:
            assignment["potd_done"] = False
    return await _sync_assignment_flags(db, assignment)


# --- rendering ---

def _status_line(label: str, link_html: str, difficulty: str, done: bool) -> str:
    mark = "✅" if done else "⬜"
    body = f"<s>{link_html}</s>" if done else link_html
    diff = f" <i>({tg.esc(difficulty)})</i>" if difficulty else ""
    return f"{mark} {label}{body}{diff}"


async def _qmap(db: AsyncIOMotorDatabase, qids: list[ObjectId]) -> dict[ObjectId, dict[str, Any]]:
    if not qids:
        return {}
    docs = await dbmod.questions(db).find({"_id": {"$in": qids}}).to_list(None)
    return {d["_id"]: d for d in docs}


async def render_assignment(db: AsyncIOMotorDatabase, assignment: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    date = assignment["date"]
    potd = assignment["potd"]
    rec_ids = assignment.get("recommended", [])
    rec_done = set(assignment.get("recommended_done", []))
    qmap = await _qmap(db, rec_ids)

    lines = [f"🗓️ <b>Your DSA set for {tg.esc(date)}</b>", ""]
    # POTD
    potd_link = tg.link(potd.get("title") or potd.get("slug") or "POTD", potd.get("link") or "")
    lines.append(_status_line("POTD: ", potd_link, potd.get("difficulty", ""), assignment.get("potd_done", False)))

    rows: list[list[dict[str, str]]] = []
    if not assignment.get("potd_done"):
        rows.append([tg.button("✅ Done: POTD", f"d:p:{date}")])
    else:
        rows.append([tg.button("↩️ Undo: POTD", f"u:p:{date}")])

    if rec_ids:
        lines.append("")
        for i, qid in enumerate(rec_ids, start=1):
            q = qmap.get(qid)
            if not q:
                continue
            done = qid in rec_done
            qlink = tg.link(q.get("title", "?"), q.get("link", ""))
            lines.append(_status_line(f"{i}. ", qlink, q.get("difficulty", ""), done))
            short = (q.get("title", "")[:28]).strip()
            if not done:
                rows.append([tg.button(f"✅ Done: {short}", f"d:q:{qid}")])
            else:
                rows.append([tg.button(f"↩️ Undo: {short}", f"u:q:{qid}")])
    else:
        lines.append("")
        lines.append("🎉 You've cleared the bank — only the POTD remains. Nice work!")

    keyboard = tg.keyboard(rows) if rows else None
    return "\n".join(lines), keyboard


def render_potd_only(assignment: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    potd = assignment["potd"]
    date = assignment["date"]
    done = assignment.get("potd_done", False)
    link = tg.link(potd.get("title") or potd.get("slug") or "POTD", potd.get("link") or "")
    text = "🔥 <b>LeetCode Problem of the Day</b>\n" + _status_line("", link, potd.get("difficulty", ""), done)
    btn = tg.button("↩️ Undo: POTD", f"u:p:{date}") if done else tg.button("✅ Done: POTD", f"d:p:{date}")
    return text, tg.keyboard([[btn]])


# --- command handlers ---

WELCOME = (
    "👋 <b>Welcome to DSA Daily!</b>\n\n"
    "Every morning (09:30 SGT) I'll send you 3 problems: the LeetCode Problem of the Day "
    "plus 2 picks from a curated bank. Tap <b>✅ Done</b> as you solve them "
    "(tapped one by mistake? <b>↩️ Undo</b> puts it back). "
    "At 22:00 SGT I'll nudge you about anything still open.\n\n"
    "Commands: /today /potd /pending /completed /stats /progress /help"
)

HELP = (
    "<b>DSA Daily — commands</b>\n"
    "/today — today's set with current status\n"
    "/potd — just the LeetCode Problem of the Day\n"
    "/pending — today's still-open items\n"
    "/completed (/list) — everything you've marked done\n"
    "/stats — totals, difficulty/topic breakdown, streak, completion rate\n"
    "/progress — sheet-1 / sheet-2 progress\n"
    "/help — this message\n\n"
    "You get 3 problems each morning (09:30 SGT); evening reminder at 22:00 SGT. "
    "Recommendations come from sheet 1 until you've cleared it, then sheet 2. "
    "Completed problems never come back."
)


async def cmd_start(db: AsyncIOMotorDatabase, user: dict, chat_id: int) -> None:
    await tg.send_message(chat_id, WELCOME)
    # If it's already past the morning send, deliver today's set immediately.
    potd = await leetcode.get_potd()
    assignment = await ensure_assignment(db, user["_id"], potd)
    text, kb = await render_assignment(db, assignment)
    await tg.send_long(chat_id, text, kb)


async def cmd_today(db: AsyncIOMotorDatabase, user: dict, chat_id: int) -> None:
    potd = await leetcode.get_potd()
    assignment = await ensure_assignment(db, user["_id"], potd)
    text, kb = await render_assignment(db, assignment)
    await tg.send_long(chat_id, text, kb)


async def cmd_potd(db: AsyncIOMotorDatabase, user: dict, chat_id: int) -> None:
    potd = await leetcode.get_potd()
    assignment = await ensure_assignment(db, user["_id"], potd)
    text, kb = render_potd_only(assignment)
    await tg.send_message(chat_id, text, kb)


def assignment_has_open(assignment: dict[str, Any]) -> bool:
    if not assignment.get("potd_done"):
        return True
    rec_done = set(assignment.get("recommended_done", []))
    return any(q not in rec_done for q in assignment.get("recommended", []))


async def render_pending(
    db: AsyncIOMotorDatabase, assignment: dict[str, Any], header: str
) -> tuple[str, dict[str, Any] | None, bool]:
    rec_done = set(assignment.get("recommended_done", []))
    open_ids = [q for q in assignment.get("recommended", []) if q not in rec_done]
    qmap = await _qmap(db, open_ids)

    lines = [header, ""]
    rows: list[list[dict[str, str]]] = []
    if not assignment.get("potd_done"):
        link = tg.link(assignment["potd"].get("title") or "POTD", assignment["potd"].get("link") or "")
        lines.append(_status_line("POTD: ", link, assignment["potd"].get("difficulty", ""), False))
        rows.append([tg.button("✅ Done: POTD", f"d:p:{assignment['date']}")])
    for qid in open_ids:
        q = qmap.get(qid)
        if not q:
            continue
        lines.append(_status_line("• ", tg.link(q.get("title", "?"), q.get("link", "")), q.get("difficulty", ""), False))
        rows.append([tg.button(f"✅ Done: {(q.get('title','')[:28]).strip()}", f"d:q:{qid}")])
    any_open = bool(rows)
    return "\n".join(lines), (tg.keyboard(rows) if rows else None), any_open


async def cmd_pending(db: AsyncIOMotorDatabase, user: dict, chat_id: int) -> None:
    potd = await leetcode.get_potd()
    assignment = await ensure_assignment(db, user["_id"], potd)
    text, kb, any_open = await render_pending(db, assignment, "⏳ <b>Still open today</b>")
    if not any_open:
        await tg.send_message(chat_id, "🎉 Nothing pending — you've completed today's set!")
        return
    await tg.send_long(chat_id, text, kb)


async def cmd_completed(db: AsyncIOMotorDatabase, user: dict, chat_id: int) -> None:
    docs = await dbmod.progress(db).find({"user_id": user["_id"]}).sort("completed_at", -1).to_list(None)
    if not docs:
        await tg.send_message(chat_id, "You haven't marked anything done yet. Tap ✅ on /today to start!")
        return
    qmap = await _qmap(db, [d["question_id"] for d in docs])
    lines = [f"✅ <b>Completed ({len(docs)})</b>", ""]
    for i, d in enumerate(docs, start=1):
        q = qmap.get(d["question_id"])
        if not q:
            continue
        lines.append(f"{i}. {tg.link(q.get('title','?'), q.get('link',''))} <i>({tg.esc(q.get('difficulty',''))})</i>")
    await tg.send_long(chat_id, "\n".join(lines))


async def cmd_stats(db: AsyncIOMotorDatabase, user: dict, chat_id: int) -> None:
    s = await stats_mod.compute_user_stats(db, user["_id"])
    diff = s["by_difficulty"]
    top_topics = list(s["by_topic"].items())[:8]
    topic_str = ", ".join(f"{t} {c}" for t, c in top_topics) or "—"
    lines = [
        "📊 <b>Your stats</b>",
        f"Total done: <b>{s['total_done']}</b>",
        f"By difficulty: Easy {diff['Easy']} · Medium {diff['Medium']} · Hard {diff['Hard']}"
        + (f" · Unknown {diff['Unknown']}" if diff.get('Unknown') else ""),
        f"Top topics: {topic_str}",
        f"Current streak: <b>{s['current_streak']}</b> day(s)",
        f"Sheet-1 completion: {s['sheet1_done']}/{s['sheet1_total']} ({s['sheet1_pct']*100:.0f}%)",
        f"Daily completion rate: {s['daily_completion_rate']*100:.0f}%",
        f"POTD solved: {s['potd_solved']}",
    ]
    await tg.send_long(chat_id, "\n".join(lines))


async def cmd_progress(db: AsyncIOMotorDatabase, user: dict, chat_id: int) -> None:
    p = await stats_mod.compute_progress(db, user["_id"])
    lines = [
        "🧭 <b>Sheet progress</b>",
        f"Sheet 1: {p['sheet1_done']}/{p['sheet1_total']}",
        f"Sheet 2: {p['sheet2_done']}/{p['sheet2_total']}",
        f"Currently drawing from: <b>Sheet {p['current_sheet']}</b>",
    ]
    await tg.send_message(chat_id, "\n".join(lines))


async def cmd_help(db: AsyncIOMotorDatabase, user: dict, chat_id: int) -> None:
    await tg.send_message(chat_id, HELP)


_COMMAND_MAP = {
    "start": cmd_start,
    "today": cmd_today,
    "potd": cmd_potd,
    "pending": cmd_pending,
    "completed": cmd_completed,
    "list": cmd_completed,
    "stats": cmd_stats,
    "progress": cmd_progress,
    "help": cmd_help,
}


def _parse_command(text: str) -> str | None:
    if not text or not text.startswith("/"):
        return None
    token = text.split()[0][1:]          # strip leading slash, drop args
    token = token.split("@")[0].lower()  # strip @botname suffix
    return token if token in _COMMAND_MAP else None


# --- update dispatcher ---

async def handle_update(update: dict[str, Any]) -> None:
    db = dbmod.get_db()
    if "message" in update:
        await _handle_message(db, update["message"])
    elif "callback_query" in update:
        await _handle_callback(db, update["callback_query"])
    # other update types are ignored


async def _handle_message(db: AsyncIOMotorDatabase, message: dict[str, Any]) -> None:
    tg_user = message.get("from")
    chat = message.get("chat")
    if not tg_user or not chat:
        return
    text = message.get("text", "") or ""
    cmd = _parse_command(text)
    if cmd is None:
        return  # ignore non-command text in v1 (NL intent is a later extension)
    if not _rate_ok(tg_user["id"]):
        return
    user = await register_user(db, tg_user, chat["id"])
    handler = _COMMAND_MAP[cmd]
    await handler(db, user, chat["id"])


async def _handle_callback(db: AsyncIOMotorDatabase, cq: dict[str, Any]) -> None:
    tg_user = cq.get("from")
    data = cq.get("data", "") or ""
    cq_id = cq["id"]
    message = cq.get("message") or {}
    chat = message.get("chat") or {}
    if not tg_user or not chat:
        await tg.answer_callback_query(cq_id)
        return
    if not _rate_ok(tg_user["id"]):
        await tg.answer_callback_query(cq_id, "Slow down a moment ⏳")
        return

    user = await register_user(db, tg_user, chat["id"])
    user_id = user["_id"]

    parts = data.split(":")
    action, target = (parts[0], parts[1]) if len(parts) >= 2 else ("", "")
    undo = action == "u"
    assignment: dict[str, Any] | None = None
    note = "Marked as not done ↩️" if undo else "Marked done ✅"

    if action in ("d", "u") and target == "p":          # <a>:p:<date>  (POTD)
        date = parts[2] if len(parts) > 2 else today_str()
        assignment = await dbmod.daily_assignments(db).find_one({"user_id": user_id, "date": date})
        if assignment:
            assignment = (
                await apply_uncompletion(db, assignment, potd=True)
                if undo
                else await apply_completion(db, assignment, potd=True, via="button")
            )
    elif action in ("d", "u") and target == "q" and len(parts) > 2:  # <a>:q:<qid>  (bank)
        try:
            qid = ObjectId(parts[2])
        except (InvalidId, TypeError):
            await tg.answer_callback_query(cq_id, "Unknown item")
            return
        assignment = await dbmod.daily_assignments(db).find_one(
            {"user_id": user_id, "recommended": qid}
        ) or await dbmod.daily_assignments(db).find_one({"user_id": user_id, "date": today_str()})
        if assignment:
            assignment = (
                await apply_uncompletion(db, assignment, qid=qid)
                if undo
                else await apply_completion(db, assignment, qid=qid, via="button")
            )
    else:
        await tg.answer_callback_query(cq_id, "Unknown action")
        return

    await tg.answer_callback_query(cq_id, note)
    # Re-render the message in place to reflect the new state.
    if assignment and message.get("message_id"):
        text, kb = await render_assignment(db, assignment)
        try:
            await tg.edit_message_text(chat["id"], message["message_id"], text, kb)
        except Exception:
            pass  # message may be a /potd-only view or already edited; ignore
