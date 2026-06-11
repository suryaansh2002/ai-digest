import html
import logging
from datetime import datetime, timedelta, timezone

import httpx

from app.config import local_today, settings

log = logging.getLogger(__name__)

TG_BASE = "https://api.telegram.org"
MAX_CHARS = 4096
SOFT_LIMIT = 3800
MIN_CHUNK = 1500


def _default_chat_id() -> str | None:
    return settings.telegram_chat_id


async def log_message(
    chat_id: int | str | None,
    direction: str,
    text: str,
    *,
    kind: str = "text",
    message_id: int | None = None,
) -> None:
    """Best-effort append to the per-chat transcript (`messages` collection). Never raises —
    transcript logging must not break a reply or a send."""
    if chat_id is None:
        return
    from app.db import messages
    try:
        await messages.insert_one({
            "chat_id": chat_id,
            "direction": direction,          # "in" | "out"
            "kind": kind,                    # "text" | "command" | "callback" | "document"
            "text": (text or "")[:8000],
            "message_id": message_id,
            "ts": datetime.now(timezone.utc),
        })
    except Exception as e:
        log.debug("log_message failed (%s): %s", chat_id, e)


async def send(
    text: str,
    chat_id: int | str | None = None,
    parse_mode: str = "HTML",
    reply_markup: dict | None = None,
) -> bool:
    """Send one message (optionally with an inline keyboard via `reply_markup`). Returns True only
    on a confirmed 2xx from Telegram so callers can tell real delivery from failure — the pipeline
    marks a digest's items `sent` only after delivery actually succeeds (see run_pipeline)."""
    if not settings.telegram_bot_token:
        log.info("Telegram not configured; skipping send")
        return False
    target = chat_id if chat_id is not None else _default_chat_id()
    if target is None:
        log.info("No chat_id to send to; skipping")
        return False
    url = f"{TG_BASE}/bot{settings.telegram_bot_token}/sendMessage"
    payload: dict = {
        "chat_id": target,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    try:
        async with httpx.AsyncClient(timeout=20.0) as http:
            r = await http.post(url, json=payload)
            if r.status_code >= 400:
                log.warning(
                    "Telegram send to %s failed (%s): %s",
                    target,
                    r.status_code,
                    r.text,
                )
                return False
            await log_message(target, "out", text, kind="text")
            return True
    except Exception as e:
        log.warning("Telegram send to %s error: %s", target, e)
        return False


async def send_photo(
    content: bytes,
    caption: str | None = None,
    chat_id: int | str | None = None,
    parse_mode: str = "HTML",
    filename: str = "image.jpg",
    reply_markup: dict | None = None,
) -> bool:
    """Send an image (e.g. the PayNow QR) via sendPhoto so it renders inline, optionally with an
    inline keyboard. Returns True only on a confirmed 2xx, matching the other senders."""
    if not settings.telegram_bot_token:
        log.info("Telegram not configured; skipping send_photo")
        return False
    target = chat_id if chat_id is not None else _default_chat_id()
    if target is None:
        log.info("No chat_id to send to; skipping")
        return False
    url = f"{TG_BASE}/bot{settings.telegram_bot_token}/sendPhoto"
    data = {"chat_id": str(target)}
    if caption:
        data["caption"] = caption[:1024]
        data["parse_mode"] = parse_mode
    if reply_markup is not None:
        import json as _json
        data["reply_markup"] = _json.dumps(reply_markup)
    files = {"photo": (filename, content, "image/jpeg")}
    try:
        async with httpx.AsyncClient(timeout=60.0) as http:
            r = await http.post(url, data=data, files=files)
            if r.status_code >= 400:
                log.warning("Telegram sendPhoto to %s failed (%s): %s", target, r.status_code, r.text)
                return False
            await log_message(target, "out", "[photo]", kind="photo")
            return True
    except Exception as e:
        log.warning("Telegram sendPhoto to %s error: %s", target, e)
        return False


async def send_document(
    content: bytes,
    filename: str,
    caption: str | None = None,
    chat_id: int | str | None = None,
    parse_mode: str = "HTML",
) -> bool:
    """Upload a file (e.g. the weekly PDF) via sendDocument. Returns True only on a
    confirmed 2xx, matching send()/send_long() so callers can tell real delivery from
    failure. `content` is the raw file bytes; `caption` is optional (Telegram caps it
    at 1024 chars)."""
    if not settings.telegram_bot_token:
        log.info("Telegram not configured; skipping send_document")
        return False
    target = chat_id if chat_id is not None else _default_chat_id()
    if target is None:
        log.info("No chat_id to send to; skipping")
        return False
    url = f"{TG_BASE}/bot{settings.telegram_bot_token}/sendDocument"
    data = {"chat_id": str(target)}
    if caption:
        data["caption"] = caption[:1024]
        data["parse_mode"] = parse_mode
    files = {"document": (filename, content, "application/pdf")}
    try:
        async with httpx.AsyncClient(timeout=60.0) as http:
            r = await http.post(url, data=data, files=files)
            if r.status_code >= 400:
                log.warning(
                    "Telegram sendDocument to %s failed (%s): %s",
                    target,
                    r.status_code,
                    r.text,
                )
                return False
            await log_message(target, "out", f"[document: {filename}]", kind="document")
            return True
    except Exception as e:
        log.warning("Telegram sendDocument to %s error: %s", target, e)
        return False


async def edit_reply_markup(chat_id: int | str, message_id: int, reply_markup: dict) -> None:
    """Update just the inline keyboard on an existing message (e.g. to show ✓ on a multi-select
    toggle during onboarding). Best-effort; never raises."""
    if not settings.telegram_bot_token:
        return
    url = f"{TG_BASE}/bot{settings.telegram_bot_token}/editMessageReplyMarkup"
    try:
        async with httpx.AsyncClient(timeout=20.0) as http:
            await http.post(url, json={"chat_id": chat_id, "message_id": message_id,
                                       "reply_markup": reply_markup})
    except Exception as e:
        log.debug("editMessageReplyMarkup failed: %s", e)


async def answer_callback_query(callback_query_id: str | None, text: str | None = None) -> None:
    """Acknowledge an inline-button tap so Telegram clears the button's loading spinner.
    Best-effort; never raises."""
    if not settings.telegram_bot_token or not callback_query_id:
        return
    url = f"{TG_BASE}/bot{settings.telegram_bot_token}/answerCallbackQuery"
    payload: dict = {"callback_query_id": callback_query_id}
    if text:
        payload["text"] = text
    try:
        async with httpx.AsyncClient(timeout=20.0) as http:
            await http.post(url, json=payload)
    except Exception as e:
        log.debug("answerCallbackQuery failed: %s", e)


def _split_chunks(text: str) -> list[str]:
    """Split text into <=SOFT_LIMIT chunks, preferring paragraph boundaries."""
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= SOFT_LIMIT:
            chunks.append(remaining)
            break
        cut = remaining.rfind("\n\n", 0, SOFT_LIMIT)
        if cut < MIN_CHUNK:
            cut = SOFT_LIMIT
        chunks.append(remaining[:cut])
        remaining = remaining[cut:].lstrip("\n")
    return chunks


async def send_long(text: str, chat_id: int | str | None = None,
                    reply_markup: dict | None = None) -> bool:
    """Send a (possibly chunked) message. Returns True only if every chunk was delivered.
    An optional inline keyboard is attached to the final chunk (e.g. the daily's deep-read row)."""
    chunks = _split_chunks(text)
    if len(chunks) <= 1:
        return await send(text, chat_id=chat_id, reply_markup=reply_markup)
    total = len(chunks)
    ok = True
    for i, chunk in enumerate(chunks, 1):
        rm = reply_markup if i == total else None   # keyboard on the last chunk only
        sent_ok = await send(f"<b>({i}/{total})</b>\n{chunk}", chat_id=chat_id, reply_markup=rm)
        ok = ok and sent_ok
    return ok


async def broadcast_long(text: str) -> int:
    """Broadcast to all active subscribers. Returns the count of users to whom
    delivery actually SUCCEEDED (not merely attempted), so the caller can decide
    whether the digest counts as delivered."""
    from app.db import users

    cursor = users.find({"active": True}, {"_id": 1})
    chat_ids = [doc["_id"] async for doc in cursor]
    if not chat_ids:
        log.info("No active users; falling back to env TELEGRAM_CHAT_ID")
        return 1 if await send_long(text) else 0

    delivered = 0
    for cid in chat_ids:
        try:
            if await send_long(text, chat_id=cid):
                delivered += 1
        except Exception as e:
            log.warning("broadcast to %s failed: %s", cid, e)
    log.info("broadcast delivered to %d/%d users", delivered, len(chat_ids))
    return delivered


def _strip_command(text: str) -> str:
    cmd = text.split()[0]
    if "@" in cmd:
        cmd = cmd.split("@", 1)[0]
    return cmd.lower()


HELP_TEXT = (
    "<b>AI Digest Bot</b>\n\n"
    "/start — get started / your account\n"
    "/today — today's digest\n"
    "/yesterday — yesterday's digest\n"
    "/weekly — your latest weekly report\n"
    "/ask &lt;question&gt; — ask about recent AI news\n"
    "/summarise [N] — deep-read item N of the latest digest\n"
    "/summariseurl &lt;url&gt; — deep-read any link\n"
    "/summarisemath [N|url] — explain the maths in a paper/article\n"
    "/preferences — editions &amp; topics\n"
    "/account — subscription &amp; settings\n"
    "/help — this message"
)


def help_text() -> str:
    return HELP_TEXT


# The "/" autocomplete menu — user commands only (no admin commands; admin lives in the T5
# dashboard). Deep-read is via inline buttons, so /summarise is intentionally NOT listed.
PUBLIC_COMMANDS = [
    ("start", "Get started / your account"),
    ("today", "Today's digest"),
    ("weekly", "Your latest weekly report"),
    ("ask", "Ask about recent AI news"),
    ("preferences", "Editions & topics"),
    ("account", "Subscription & settings"),
    ("help", "Show commands"),
]


async def set_my_commands() -> None:
    """Register the / autocomplete menu (user commands only)."""
    if not settings.telegram_bot_token:
        return
    base = f"{TG_BASE}/bot{settings.telegram_bot_token}/setMyCommands"
    payload = [{"command": c, "description": d} for c, d in PUBLIC_COMMANDS]
    try:
        async with httpx.AsyncClient(timeout=20.0) as http:
            r = await http.post(base, json={"commands": payload})
            if r.status_code >= 400:
                log.warning("setMyCommands failed (%s): %s", r.status_code, r.text)
    except Exception as e:
        log.warning("set_my_commands error: %s", e)


def _parse_int_arg(text: str, default: int) -> int:
    parts = text.split()
    if len(parts) < 2:
        return default
    try:
        return int(parts[1])
    except ValueError:
        return default


def _command_args(text: str) -> str:
    """Everything after the command word, trimmed."""
    parts = text.split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


def _parse_n_or_url(text: str, default: int = 1) -> str | int:
    """Return a URL string if the arg is a URL, else an int (default if absent/bad)."""
    arg = _command_args(text)
    if not arg:
        return default
    if arg.startswith("http://") or arg.startswith("https://"):
        return arg
    try:
        return int(arg.split()[0])
    except ValueError:
        return default


# --- self-serve management (T3): /account, /preferences, /weekly, /status -----
_ED = {"tech": "Deep Tech", "business": "AI for Professionals"}


def _account_kb(status: str) -> dict:
    rows = [[{"text": "✏️ Preferences", "callback_data": "acct:prefs"}]]
    if status == "active":
        rows.append([{"text": "⏸ Pause", "callback_data": "acct:pause"},
                     {"text": "❌ Cancel", "callback_data": "acct:cancel"}])
    else:
        rows.append([{"text": "▶ Resume", "callback_data": "acct:resume"}])
    rows.append([{"text": "💳 Billing", "callback_data": "acct:billing"}])
    return {"inline_keyboard": rows}


def _prefs_kb(acct: dict) -> dict:
    rows = [[{"text": "🗂 Change editions", "callback_data": "pref:editions"}]]
    for ed in acct.get("editions", []):
        rows.append([{"text": f"✏️ {_ED.get(ed, ed)} topics", "callback_data": f"pref:retake:{ed}"}])
    return {"inline_keyboard": rows}


async def _need_account(chat_id: int):
    from app.users import accounts
    a = await accounts.get_account(chat_id)
    if not a:
        await send("You're not set up yet — send /start to begin.", chat_id=chat_id)
    return a


async def _cmd_account(chat_id: int) -> None:
    a = await _need_account(chat_id)
    if not a:
        return
    eds = ", ".join(_ED.get(e, e) for e in a.get("editions", [])) or "none"
    if settings.billing_enabled:
        bill = "active" if a.get("paid", {}).get("active") else "not active"
    else:
        bill = "free (billing not enabled yet)"
    await send(
        "<b>Your account</b>\n"
        f"Status: {a.get('status', '?')}\n"
        f"Editions: {eds}\n"
        f"Email: {html.escape(a.get('email') or '—')}\n"
        f"Billing: {bill}",
        chat_id=chat_id, reply_markup=_account_kb(a.get("status", "")))


async def _cmd_preferences(chat_id: int) -> None:
    a = await _need_account(chat_id)
    if not a:
        return
    eds = ", ".join(_ED.get(e, e) for e in a.get("editions", [])) or "none"
    await send(f"<b>Preferences</b>\nEditions: {eds}\n\nWhat would you like to change?",
               chat_id=chat_id, reply_markup=_prefs_kb(a))


async def _cmd_status(chat_id: int) -> None:
    a = await _need_account(chat_id)
    if not a:
        return
    eds = ", ".join(_ED.get(e, e) for e in a.get("editions", [])) or "none"
    await send(f"Status: <b>{a.get('status', '?')}</b> · Editions: {eds}", chat_id=chat_id)


async def _cmd_weekly(chat_id: int) -> None:
    from app.db import reports
    a = await _need_account(chat_id)
    if not a:
        return
    keys = [k for k in (a.get("email"), str(chat_id)) if k]
    doc = await reports.find_one({"recipient": {"$in": keys}}, sort=[("week_end", -1)])
    if not doc:
        await send("No weekly report yet — your first one arrives Monday.", chat_id=chat_id)
        return
    pdf = doc.get("pdf")
    if pdf:
        await send_document(bytes(pdf), f"ai-weekly-{doc.get('week_end', '')}.pdf",
                            caption=f"Your weekly briefing — {doc.get('week_end', '')}",
                            chat_id=chat_id)
    else:
        await send("Your latest weekly is being prepared — try again after the next run.",
                   chat_id=chat_id)


async def _handle_account_cb(chat_id: int, data: str) -> None:
    from app.users import accounts
    if data == "acct:prefs":
        await _cmd_preferences(chat_id)
    elif data == "acct:pause":
        await accounts.set_status(chat_id, "paused")
        await send("⏸ Paused — deliveries stopped. Use /account to resume anytime.", chat_id=chat_id)
    elif data == "acct:cancel":
        await accounts.set_status(chat_id, "canceled")
        await send("❌ Canceled. Re-subscribe anytime with /start.", chat_id=chat_id)
    elif data == "acct:resume":
        await accounts.set_status(chat_id, "active")
        await send("▶ Resumed — deliveries are back on.", chat_id=chat_id)
    elif data == "acct:billing":
        from app.users.runtime_flags import billing_enabled
        a = await accounts.get_account(chat_id)
        paid = (a or {}).get("paid") or {}
        if not billing_enabled():
            await send("Billing isn't enabled yet — you're on the free phase. 🎉", chat_id=chat_id)
        elif a and (a.get("comp") or a.get("admin")):
            await send("You have complimentary access — no payment needed. 🎁", chat_id=chat_id)
        elif paid.get("active"):
            end = paid.get("current_period_end")
            ends = end.strftime("%d %b %Y") if hasattr(end, "strftime") else "?"
            await send(f"✅ Subscribed — renews <b>{ends}</b>. PayNow again before then to renew.",
                       chat_id=chat_id)
        else:
            await send("You don't have an active subscription. Send /start to subscribe.",
                       chat_id=chat_id)


async def _handle_pref_cb(chat_id: int, data: str) -> None:
    from app.bot import onboarding
    if data == "pref:editions":
        await onboarding.edit_editions(chat_id)
    elif data.startswith("pref:retake:"):
        await onboarding.edit_profile(chat_id, data.split(":", 2)[2])


# --- manual billing (PayNow): pay step ↔ admin Activate/Cancel ----------------
async def _is_admin(chat_id) -> bool:
    if settings.telegram_chat_id and str(chat_id) == str(settings.telegram_chat_id):
        return True
    from app.users import accounts
    a = await accounts.get_account(chat_id)
    return bool(a and a.get("admin"))


def _payer_label(pay: dict) -> str:
    return f"@{pay['handle']}" if pay.get("handle") else str(pay.get("chat_id"))


async def alert_payment_pending(pay: dict) -> None:
    """Post a one-glance PENDING alert with [Activate]/[Cancel] to the admin chat (the guide's §7)."""
    pid = str(pay["_id"])
    amt = pay.get("amount")
    price = f"{pay.get('currency')} {amt:g}" if amt is not None else (pay.get("currency") or "—")
    prov = (pay.get("provider") or "").upper()
    prov_s = f" · {prov}" if prov else ""
    txt = (f"💰 <b>PENDING</b> · {html.escape(_payer_label(pay))} · "
           f"{html.escape(pay.get('email') or '—')} · {price}{prov_s} — they tapped “I've paid”.")
    kb = {"inline_keyboard": [[
        {"text": "✅ Activate", "callback_data": f"pay:act:{pid}"},
        {"text": "✖ Cancel", "callback_data": f"pay:cancel:{pid}"}]]}
    await send(txt, chat_id=settings.telegram_chat_id, reply_markup=kb)


async def activate_payment(pid: str) -> dict | None:
    """Confirm a payment: mark it active + extend the account's period + DM the subscriber. Returns
    the account, or None if the payment is gone/already handled. Shared by the bot button + dashboard."""
    from datetime import datetime, timezone
    from app.users import accounts, payments
    pay = await payments.get_payment(pid)
    if not pay or pay.get("status") == "active":
        return None
    await payments.set_status(pid, "active", paid_at=datetime.now(timezone.utc))
    acct = await accounts.activate_subscription(pay["chat_id"], settings.sub_period_days)
    end = (acct.get("paid") or {}).get("current_period_end") if acct else None
    ends = end.strftime("%d %b %Y") if hasattr(end, "strftime") else "soon"
    await send(f"🎉 Payment confirmed — you're subscribed! Your access renews <b>{ends}</b>. "
               "We'll remind you before then.", chat_id=pay["chat_id"])
    return acct


async def _handle_pay_cb(chat_id: int, data: str) -> None:
    from app.users import payments
    parts = data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    pid = parts[2] if len(parts) > 2 else ""

    if action == "rgn":    # the SUBSCRIBER picked a pay region → show the matching instructions
        from app.bot import onboarding
        from app.users import accounts
        acct = await accounts.get_account(chat_id)
        if not acct:
            return
        if pid == "in":
            await onboarding.send_upi_prompt(chat_id, acct, intro="<b>Pay with UPI (India):</b>")
        else:
            await onboarding.send_pay_prompt(chat_id, acct, intro="<b>Pay with PayNow (Singapore):</b>")
        return

    if action == "paid":   # the SUBSCRIBER tapped "I've paid"
        await send("🙏 Thanks! We'll confirm your payment and switch you on shortly "
                   "(usually within a few hours).", chat_id=chat_id)
        pay = await payments.get_payment(pid)
        if pay:
            await alert_payment_pending(pay)
        return

    # Admin-only actions.
    if not await _is_admin(chat_id):
        return
    pay = await payments.get_payment(pid)
    if not pay:
        await send("That payment record no longer exists.", chat_id=chat_id)
        return
    if action == "act":
        acct = await activate_payment(pid)
        if acct is None:
            await send(f"⚠️ Already handled — {_payer_label(pay)} is not pending.", chat_id=chat_id)
        else:
            end = (acct.get("paid") or {}).get("current_period_end")
            ends = end.strftime("%d %b %Y") if hasattr(end, "strftime") else "?"
            await send(f"✅ Activated · {_payer_label(pay)} · renews {ends}", chat_id=chat_id)
    elif action == "cancel":
        await payments.set_status(pid, "canceled")
        await send(f"✖ Canceled · {_payer_label(pay)}", chat_id=chat_id)


async def _handle_deepread(chat_id: int, data: str) -> None:
    """🔎 Deep-read button: `read:<edition>:<date>:<idx>` → edition-aware deep-read of that item."""
    from app.digest.pipeline import deepread_digest_item
    parts = data.split(":")
    if len(parts) != 4:
        return
    _, edition, date, idx = parts
    try:
        n = int(idx)
    except ValueError:
        return
    await send("<i>Reading the article…</i>", chat_id=chat_id)
    await send_long(await deepread_digest_item(edition, date, n, user=chat_id), chat_id=chat_id)


async def _latest_digest_ref(chat_id: int):
    """(edition, date) of the most-recent digest among the chat's editions (default tech for
    non-account/legacy users); business wins same-day ties. Used by typed /summarise N."""
    from app.users import accounts
    from app.db import digests, digests_business
    a = await accounts.get_account(chat_id)
    editions = a.get("editions") if a else None
    cands = []
    if not editions or "tech" in editions:
        d = await digests.find_one({}, sort=[("date", -1)])
        if d:
            cands.append(("tech", d))
    if editions and "business" in editions:
        d = await digests_business.find_one({}, sort=[("date", -1)])
        if d:
            cands.append(("business", d))
    if not cands:
        return None
    edition, d = max(cands, key=lambda x: (x[1]["_id"], 1 if x[0] == "business" else 0))
    return edition, d["_id"]


async def _send_digest(chat_id: int, edition: str, date: str, doc: dict) -> None:
    """Send a stored digest's markdown with the 🔎 deep-read keyboard attached (so /today and
    /yesterday carry the same buttons as the live morning delivery)."""
    from app.users.delivery import _deepread_kb
    kb = _deepread_kb(edition, date, len(doc.get("article_ids", [])))
    await send_long(doc["markdown"], chat_id=chat_id, reply_markup=kb)


async def _user_editions(chat_id: int) -> list[str]:
    """Editions this chat should see: its account's editions, or tech for legacy/no-account users."""
    from app.users import accounts
    a = await accounts.get_account(chat_id)
    return (a.get("editions") if a else None) or ["tech"]


async def _send_digests_for(chat_id: int, date: str, *, label: str) -> None:
    """Send the digest(s) for `date` for each edition the chat subscribes to — a both-user gets
    two messages (Deep Tech then AI for Professionals), each with its own deep-read keyboard."""
    from app.db import digests, digests_business
    eds = await _user_editions(chat_id)
    ordered = [e for e in ("tech", "business") if e in eds]   # stable display order
    sent_any = False
    for ed in ordered:
        coll = digests_business if ed == "business" else digests
        doc = await coll.find_one({"_id": date})
        if doc and doc.get("markdown"):
            await _send_digest(chat_id, ed, date, doc)
            sent_any = True
    if not sent_any:
        await send(f"<i>No digest {label}.</i>", chat_id=chat_id)


async def _is_disabled(chat_id) -> bool:
    """Whether this chat's account is hard-disabled (banned). Cheap _id lookup; None for non-accounts."""
    if chat_id is None:
        return False
    from app.users import accounts
    acct = await accounts.get_account(chat_id)
    return bool(acct and acct.get("disabled"))


async def _handle_callback(cq: dict) -> dict:
    """Handle an inline-button tap (callback_query). T1: log it to the transcript and ACK so the
    button's spinner clears. The real button semantics (onboarding steps, deep-read) are added in
    T2/T3, dispatched on the callback `data` prefix (e.g. 'onb:…', 'read:…')."""
    data = cq.get("data") or ""
    msg = cq.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    message_id = msg.get("message_id")
    await log_message(chat_id, "in", data, kind="callback")
    await answer_callback_query(cq.get("id"))
    if await _is_disabled(chat_id):  # banned accounts can't drive buttons either
        return {"ok": True}
    # Always return 200, even if a handler throws — otherwise Telegram retries the SAME callback
    # repeatedly (a handler bug once spammed "Thanks" in a loop). Log and move on.
    try:
        if data.startswith("onb:"):
            from app.bot import onboarding
            await onboarding.handle_callback(chat_id, message_id, data)
        elif data.startswith("acct:"):
            await _handle_account_cb(chat_id, data)
        elif data.startswith("pref:"):
            await _handle_pref_cb(chat_id, data)
        elif data.startswith("pay:"):
            await _handle_pay_cb(chat_id, data)
        elif data.startswith("read:"):
            await _handle_deepread(chat_id, data)
    except Exception:
        log.exception("callback handler failed for %r (chat %s)", data, chat_id)
    return {"ok": True}


async def handle_update(update: dict) -> dict:
    from app.db import digests, users
    from app.digest.pipeline import (
        answer_question,
        deepread_digest_item,
        summarise_math,
        summarise_url,
    )

    # Inline-button taps arrive as callback_query, not message.
    cq = update.get("callback_query")
    if cq:
        return await _handle_callback(cq)

    msg = update.get("message") or update.get("channel_post") or {}
    chat = msg.get("chat") or {}
    sender_id = chat.get("id")
    if sender_id is None:
        return {"ok": True}

    text = (msg.get("text") or "").strip()
    # Log ALL inbound messages to the transcript (even non-commands), before the command filter.
    if text:
        await log_message(sender_id, "in", text,
                          kind="command" if text.startswith("/") else "text",
                          message_id=msg.get("message_id"))

    # Hard-disabled (banned) accounts: record the attempt above, then refuse to act.
    if await _is_disabled(sender_id):
        if text.startswith("/"):
            await send("Your account has been disabled. Contact support if you think this is a mistake.",
                       chat_id=sender_id)
        return {"ok": True}

    if not text:
        return {"ok": True}
    if not text.startswith("/"):
        # Mid-onboarding text input (email / code) is consumed by the FSM; otherwise a no-op.
        from app.bot import onboarding
        await onboarding.handle_text(sender_id, text)
        return {"ok": True}

    from_user = msg.get("from") or {}
    username = from_user.get("username")
    first_name = from_user.get("first_name") or chat.get("first_name")

    cmd = _strip_command(text)

    if cmd == "/start":
        from app.bot import onboarding
        await onboarding.start(sender_id, username)
    elif cmd == "/stop":
        await users.update_one(
            {"_id": sender_id},
            {"$set": {"active": False}},
        )
        await send(
            "Unsubscribed. Send /start to rejoin anytime.",
            chat_id=sender_id,
        )
    elif cmd == "/today":
        await _send_digests_for(sender_id, local_today().isoformat(), label="yet today")
    elif cmd == "/yesterday":
        iso = (local_today() - timedelta(days=1)).isoformat()
        await _send_digests_for(sender_id, iso, label="for yesterday")
    elif cmd in ("/summarise", "/summarize"):
        n = _parse_int_arg(text, default=1)
        ref = await _latest_digest_ref(sender_id)
        if not ref:
            await send("<i>No digest available yet.</i>", chat_id=sender_id)
        else:
            await send("<i>Reading the article…</i>", chat_id=sender_id)
            result = await deepread_digest_item(ref[0], ref[1], n, user=sender_id)
            await send_long(result, chat_id=sender_id)
    elif cmd in ("/summariseurl", "/summarizeurl"):
        url = _command_args(text)
        await send("<i>Reading the article…</i>", chat_id=sender_id)
        result = await summarise_url(url, user=sender_id)
        await send_long(result, chat_id=sender_id)
    elif cmd in ("/summarisemath", "/summarizemath"):
        target = _parse_n_or_url(text, default=1)
        await send("<i>Working through the maths…</i>", chat_id=sender_id)
        result = await summarise_math(target, user=sender_id)
        await send_long(result, chat_id=sender_id)
    elif cmd == "/ask":
        question = _command_args(text)
        await send("<i>Thinking…</i>", chat_id=sender_id)
        result = await answer_question(question, user=sender_id)
        await send_long(result, chat_id=sender_id)
    elif cmd == "/account":
        await _cmd_account(sender_id)
    elif cmd in ("/preferences", "/settings"):
        await _cmd_preferences(sender_id)
    elif cmd == "/weekly":
        await _cmd_weekly(sender_id)
    elif cmd == "/status":
        await _cmd_status(sender_id)
    elif cmd == "/pause":
        await _handle_account_cb(sender_id, "acct:pause")
    elif cmd == "/cancel":
        await _handle_account_cb(sender_id, "acct:cancel")
    elif cmd == "/help":
        await send(help_text(), chat_id=sender_id)
    else:
        await send("Unknown command. Try /help.", chat_id=sender_id)

    return {"ok": True}
