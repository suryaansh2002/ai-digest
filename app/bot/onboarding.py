"""In-bot onboarding flow (Telegram-first, T2).

A small state machine over the `bot_state` collection that walks a new user through:
  pick edition(s) → questionnaire (§9, inline keyboards) → email → 6-digit code verify → active.

`/start` is the state-aware front door (telegram.handle_update routes to `start`):
  - active account        → home text
  - onboarding in progress→ resume the current step
  - new                   → welcome + [Get Started]

Button taps arrive as callbacks with an `onb:` prefix (telegram._handle_callback routes to
`handle_callback`); typed email/code arrive as plain text (routed to `handle_text`).

Identity is the Telegram `chat_id` (accounts._id). The full draft (editions, partial answers,
pending email + code) lives in `bot_state`; only on successful code-verify is it committed to the
account (set_editions/set_profile/set_email/activate). Billing is off, so activation = done.
"""
from __future__ import annotations

import html
import logging
import random
import time

from app.config import REPO_ROOT, settings
from app.users import accounts
from app.users.runtime_flags import billing_enabled
from app.bot import telegram
from app.reports.profiles import questionnaire

log = logging.getLogger(__name__)

CODE_TTL = 600  # seconds a verification code stays valid

_EDLABEL = {"tech": "Deep Tech", "business": "AI for Professionals"}
_QUESTION_PROMPTS = {
    "role": "Your role?",
    "goals": "Why are you here? (pick up to 2)",
    "depth": "How deep should we go?",
    "interests": "What do you most want? (pick any)",
    "industry": "Your industry? (optional)",
    "subfields": "Which areas? (pick any)",
}

_WELCOME = (
    "👋 <b>Welcome to AI Digest.</b>\n\n"
    "AI is moving faster than anyone can keep up with, and most of it is noise — staying genuinely "
    "informed shouldn't take hours you don't have.\n\n"
    "Whether you're <b>deep in the field</b> (an AI researcher, engineer, or practitioner) or a "
    "<b>busy professional or executive</b> who just needs to stay ahead, we'll tune it to you.\n\n"
    "Let's set up your profile."
)


def _now() -> int:
    return int(time.time())


def _home_text() -> str:
    return ("✅ You're all set. Your digest arrives each morning.\n\n"
            "Try <b>/today</b> for today's digest or <b>/ask</b> a question about recent AI news.")


# --- bot_state helpers --------------------------------------------------------
async def _state(chat_id: int) -> dict | None:
    from app.db import bot_state
    return await bot_state.find_one({"_id": chat_id})


async def _set(chat_id: int, **fields) -> None:
    from app.db import bot_state
    await bot_state.update_one({"_id": chat_id}, {"$set": fields}, upsert=True)


async def _clear(chat_id: int) -> None:
    from app.db import bot_state
    await bot_state.delete_one({"_id": chat_id})


# --- keyboards ----------------------------------------------------------------
def _editions_kb() -> dict:
    return {"inline_keyboard": [
        [{"text": "Deep Tech", "callback_data": "onb:ed:tech"}],
        [{"text": "AI for Professionals", "callback_data": "onb:ed:business"}],
        [{"text": "Both", "callback_data": "onb:ed:both"}],
    ]}


def _question_kb(q: dict, sel: list[str]) -> dict:
    """One option per row (full-width) so long labels don't get truncated by Telegram."""
    multi = q["type"] == "multi"
    rows: list[list[dict]] = []
    for o in q["options"]:
        mark = "✅ " if (multi and o["key"] in sel) else ""
        cb = f"onb:tog:{o['key']}" if multi else f"onb:opt:{o['key']}"
        rows.append([{"text": mark + o["label"], "callback_data": cb}])
    footer: list[dict] = []
    if multi:
        footer.append({"text": "✅ Done", "callback_data": "onb:done"})
    if q["type"] == "single_optional":
        footer.append({"text": "Skip", "callback_data": "onb:skip"})
    if footer:
        rows.append(footer)
    return {"inline_keyboard": rows}


# --- question plan (flattened across chosen editions) -------------------------
def _plan(editions: list[str]) -> list[tuple[str, dict]]:
    """(edition, question-spec) for every question across the chosen editions, in order."""
    out: list[tuple[str, dict]] = []
    for ed in editions:
        for q in questionnaire(ed):
            out.append((ed, q))
    return out


# --- entry point --------------------------------------------------------------
async def start(chat_id: int, username: str | None = None) -> None:
    acct = await accounts.get_account(chat_id)
    if acct and acct.get("status") == "active":
        await telegram.send(_home_text(), chat_id=chat_id)
        return
    if acct and acct.get("status") in ("paused", "canceled"):
        await telegram.send(
            f"Your subscription is {acct['status']}.", chat_id=chat_id,
            reply_markup={"inline_keyboard": [[{"text": "▶ Resume", "callback_data": "acct:resume"}]]})
        return
    st = await _state(chat_id)
    if st and st.get("step"):
        await _resume(chat_id, st)
        return
    await telegram.send(
        _WELCOME, chat_id=chat_id,
        reply_markup={"inline_keyboard": [[{"text": "Get Started ▶", "callback_data": "onb:go"}]]},
    )


async def _resume(chat_id: int, st: dict) -> None:
    step = st.get("step")
    if step == "pick_editions":
        await telegram.send("Which briefing(s) do you want?", chat_id=chat_id,
                            reply_markup=_editions_kb())
    elif step == "question":
        await _send_question(chat_id, st)
    elif step == "email":
        await telegram.send("What email should we send your weekly report to?", chat_id=chat_id)
    elif step == "code":
        await _send_code(chat_id, st.get("email", ""))   # regenerate + resend
    else:
        await _clear(chat_id)
        await start(chat_id)


# --- callbacks (button taps) --------------------------------------------------
async def handle_callback(chat_id: int, message_id: int | None, data: str) -> None:
    if data == "onb:go":
        await accounts.ensure_account(chat_id)
        await _set(chat_id, mode="onboard", step="pick_editions",
                   editions=[], cursor=0, sel=[], answers={})
        await telegram.send("Which briefing(s) do you want?", chat_id=chat_id,
                            reply_markup=_editions_kb())
        return

    st = await _state(chat_id)
    if not st:
        await start(chat_id)
        return

    if data.startswith("onb:ed:"):
        choice = data.split(":", 2)[2]
        editions = ["business", "tech"] if choice == "both" else [choice]
        if st.get("mode") == "edit_editions":      # /preferences → change editions
            await accounts.set_editions(chat_id, editions)
            acct = await accounts.get_account(chat_id)
            have = set((acct.get("profile") or {}).keys())
            missing = [e for e in editions if e not in have]
            if missing:                            # newly-added edition(s) need a questionnaire
                await _set(chat_id, mode="edit", editions=missing,
                           cursor=0, sel=[], answers={}, step="question")
                await _send_question(chat_id, await _state(chat_id))
            else:
                await _clear(chat_id)
                await telegram.send(
                    "✅ Editions updated to: "
                    + ", ".join(_EDLABEL[e] for e in editions) + ".", chat_id=chat_id)
            return
        await _set(chat_id, editions=editions, cursor=0, sel=[], answers={}, step="question")
        await _send_question(chat_id, await _state(chat_id))
        return

    if st.get("step") != "question":
        return  # stale tap outside the questionnaire — ignore

    plan = _plan(st["editions"])
    cursor = st.get("cursor", 0)
    if cursor >= len(plan):
        await _to_email(chat_id)
        return
    edition, q = plan[cursor]
    valid = {o["key"] for o in q["options"]}

    if data.startswith("onb:opt:") and q["type"] in ("single", "single_optional"):
        key = data.split(":", 2)[2]
        if key in valid:
            await _record(chat_id, st, edition, q["id"], key)
            await _advance(chat_id)
    elif data == "onb:skip" and q["type"] == "single_optional":
        await _advance(chat_id)  # leave it unset
    elif data.startswith("onb:tog:") and q["type"] == "multi":
        key = data.split(":", 2)[2]
        if key in valid:
            sel = list(st.get("sel", []))
            sel = [s for s in sel if s != key] if key in sel else sel + [key]
            await _set(chat_id, sel=sel)
            if message_id is not None:
                await telegram.edit_reply_markup(chat_id, message_id, _question_kb(q, sel))
    elif data == "onb:done" and q["type"] == "multi":
        sel = list(st.get("sel", []))
        cap = q.get("max_select")
        if not sel:
            await telegram.send("Pick at least one option, then tap Done.", chat_id=chat_id)
            return
        if cap and len(sel) > cap:
            await telegram.send(f"Please pick at most {cap}.", chat_id=chat_id)
            return
        await _record(chat_id, st, edition, q["id"], sel)
        await _advance(chat_id)


async def _record(chat_id: int, st: dict, edition: str, qid: str, value) -> None:
    answers = st.get("answers", {})
    answers.setdefault(edition, {})[qid] = value
    await _set(chat_id, answers=answers)


async def _advance(chat_id: int) -> None:
    st = await _state(chat_id)
    cursor = st.get("cursor", 0) + 1
    await _set(chat_id, cursor=cursor, sel=[])
    plan = _plan(st["editions"])
    if cursor >= len(plan):
        await _questions_done(chat_id)
    else:
        await _send_question(chat_id, await _state(chat_id))


async def _questions_done(chat_id: int) -> None:
    """Terminus after the last question: onboarding → email/verify; edit → save profile(s)."""
    st = await _state(chat_id)
    if st and st.get("mode") == "edit":
        await _finalize_edit(chat_id, st)
    else:
        await _to_email(chat_id)


async def _finalize_edit(chat_id: int, st: dict) -> None:
    answers = st.get("answers", {})
    try:
        for ed, ans in answers.items():
            await accounts.set_profile(chat_id, ed, ans)
    except Exception as e:  # noqa: BLE001
        log.warning("[onboarding] edit save failed for %s: %s", chat_id, e)
        await _clear(chat_id)
        await telegram.send("Couldn't save that — send /preferences to try again.", chat_id=chat_id)
        return
    await _clear(chat_id)
    eds = ", ".join(_EDLABEL[e] for e in answers) or "your"
    await telegram.send(f"✅ Updated your {eds} preferences.", chat_id=chat_id)


async def edit_profile(chat_id: int, edition: str) -> None:
    """/preferences → re-take one edition's questionnaire (saves on completion; no email step)."""
    await _set(chat_id, mode="edit", editions=[edition], cursor=0, sel=[], answers={},
               step="question")
    await _send_question(chat_id, await _state(chat_id))


async def edit_editions(chat_id: int) -> None:
    """/preferences → change which edition(s) you receive (then fill any new edition's profile)."""
    await _set(chat_id, mode="edit_editions", step="pick_editions")
    await telegram.send("Which briefing(s) do you want?", chat_id=chat_id,
                        reply_markup=_editions_kb())


async def _send_question(chat_id: int, st: dict) -> None:
    plan = _plan(st["editions"])
    cursor = st.get("cursor", 0)
    if cursor >= len(plan):
        await _questions_done(chat_id)
        return
    edition, q = plan[cursor]
    prompt = _QUESTION_PROMPTS.get(q["id"], q["id"].title())
    header = f"<b>{_EDLABEL[edition]}</b> · {cursor + 1}/{len(plan)}"
    await telegram.send(f"{header}\n{prompt}", chat_id=chat_id,
                        reply_markup=_question_kb(q, st.get("sel", [])))


async def _to_email(chat_id: int) -> None:
    await _set(chat_id, step="email", sel=[])
    await telegram.send("Last step — what email should we send your weekly report to?",
                        chat_id=chat_id)


# --- text input (email / code) ------------------------------------------------
async def handle_text(chat_id: int, text: str) -> bool:
    """Consume a typed message if the chat is mid-onboarding at a text step. Returns True if it
    was handled (so the caller doesn't treat it as a stray message)."""
    st = await _state(chat_id)
    if not st:
        return False
    step = st.get("step")
    if step == "email":
        email = text.strip()
        try:
            accounts.normalize_email(email)
        except accounts.AccountError:
            await telegram.send("That doesn't look like a valid email — try again.", chat_id=chat_id)
            return True
        await _send_code(chat_id, accounts.normalize_email(email))
        return True
    if step == "code":
        code = text.strip()
        if _now() > st.get("code_exp", 0):
            await telegram.send("That code expired. Send /start to get a fresh one.", chat_id=chat_id)
            return True
        if code != st.get("code"):
            await telegram.send("That code doesn't match — check your email and try again "
                                "(or /start to resend).", chat_id=chat_id)
            return True
        await _finalize(chat_id, st)
        return True
    return False


async def _send_code(chat_id: int, email: str) -> None:
    from app.mailer import send_email

    code = f"{random.randint(0, 999999):06d}"
    await _set(chat_id, step="code", email=email, code=code, code_exp=_now() + CODE_TTL)
    log.info("[onboarding] verification code for %s (%s): %s", chat_id, email, code)  # dev visibility
    sent = await send_email(
        email, "Your AI Digest verification code",
        f"<p>Your verification code is <b style='font-size:20px'>{code}</b></p>"
        f"<p>It's valid for 10 minutes.</p>",
        text=f"Your AI Digest code is {code} (valid 10 minutes).",
    )
    if sent:
        await telegram.send(f"📧 I've emailed a 6-digit code to <b>{html.escape(email)}</b>. "
                            "Enter it here to verify.", chat_id=chat_id)
    else:
        # Don't claim success when the mail never went out (e.g. SMTP unconfigured on the host).
        log.warning("[onboarding] verification email to %s failed to send (SMTP)", email)
        await telegram.send(
            "⚠️ I couldn't send the verification email just now. Please double-check the address "
            "and send /start to try again. If it keeps failing, the mail service may be down.",
            chat_id=chat_id,
        )


async def _finalize(chat_id: int, st: dict) -> None:
    editions = st.get("editions", [])
    answers = st.get("answers", {})
    try:
        await accounts.set_editions(chat_id, editions)
        for ed, ans in answers.items():
            await accounts.set_profile(chat_id, ed, ans)
        await accounts.set_email(chat_id, st["email"])
        await accounts.mark_email_verified(chat_id)
    except Exception as e:  # noqa: BLE001 - bad profile etc.; keep state so the user can retry
        log.warning("[onboarding] finalize failed for %s: %s", chat_id, e)
        await telegram.send("Something went wrong saving your profile — send /start to try again.",
                            chat_id=chat_id)
        return
    await _clear(chat_id)
    # If billing is ON and this user isn't comp/admin/allowlisted, route to the PayNow pay step
    # instead of activating for free.
    acct = await accounts.get_account(chat_id)
    if billing_enabled() and not accounts.bypasses_billing(acct):
        await _to_payment(chat_id, acct)
        return
    await accounts.activate(chat_id)
    eds = " and ".join(_EDLABEL[e] for e in editions)
    extra = " and your weekly report" if "business" in editions else ""
    await telegram.send(
        f"🎉 You're in! You'll get the <b>{eds}</b> digest each morning{extra}.\n\n"
        "Try <b>/today</b> or <b>/ask</b> anytime.", chat_id=chat_id)


def _price_str() -> str:
    p = settings.sub_price
    return f"{settings.sub_currency} {p:g}"


def _qr_bytes(path: str | None = None) -> bytes | None:
    path = path or settings.paynow_qr
    if not path:
        return None
    try:
        return (REPO_ROOT / path).read_bytes()
    except Exception as e:  # noqa: BLE001
        log.warning("[onboarding] could not read QR %s: %s", path, e)
        return None


async def send_pay_prompt(chat_id: int, acct: dict, *, intro: str) -> str:
    """Create a pending payment row and DM the PayNow instructions (QR photo if available, else
    text) + an [✅ I've paid] button. Shared by the onboarding pay step AND the renewal job; does
    NOT change account status. Returns the payment id."""
    from app.users import payments

    handle = acct.get("telegram_username")
    ref = str(chat_id)   # always the chat_id — stable + unique (it's the account _id you match on)
    pay = await payments.create_pending(
        chat_id, handle=handle, email=acct.get("email"),
        amount=settings.sub_price, currency=settings.sub_currency)
    pid = str(pay["_id"])
    price = _price_str()
    payee = f" ({html.escape(settings.paynow_payee_name)})" if settings.paynow_payee_name else ""
    support = (f"\n\nQuestions or payment issues? Message {html.escape(settings.support_handle)}."
               if settings.support_handle else "")
    caption = (
        f"{intro}\n\n"
        f"PayNow <b>{price}</b> to <b>{html.escape(settings.paynow_id or 'our PayNow')}</b>{payee}\n"
        f"Reference: <b>{html.escape(ref)}</b>\n\n"
        "Then tap <b>✅ I've paid</b> — we'll confirm and switch you on (usually within a few hours)."
        f"{support}"
    )
    kb = {"inline_keyboard": [[{"text": "✅ I've paid", "callback_data": f"pay:paid:{pid}"}]]}
    if settings.pay_link:
        kb["inline_keyboard"].insert(0, [{"text": "💳 Pay online", "url": settings.pay_link}])

    qr = _qr_bytes()
    sent = False
    if qr:
        sent = await telegram.send_photo(qr, caption=caption, chat_id=chat_id, reply_markup=kb)
    if not sent:
        await telegram.send(caption, chat_id=chat_id, reply_markup=kb)
    return pid


async def send_upi_prompt(chat_id: int, acct: dict, *, intro: str) -> str:
    """India/UPI counterpart to send_pay_prompt: create a pending payment (provider=upi) and DM the
    UPI instructions (QR photo if available, else text) + an [✅ I've paid] button. Returns the pid."""
    from app.users import payments

    ref = str(chat_id)   # always the chat_id — stable + unique (it's the account _id you match on)
    amount = settings.upi_price                       # may be None → rely on the QR's own amount
    currency = settings.upi_currency or "INR"
    pay = await payments.create_pending(
        chat_id, handle=acct.get("telegram_username"), email=acct.get("email"),
        amount=amount, currency=currency, provider="upi")
    pid = str(pay["_id"])
    upi = html.escape(settings.upi_id or "our UPI ID")
    amt = f"<b>{currency} {amount:g}</b> " if amount is not None else ""
    support = (f"\n\nQuestions or payment issues? Message {html.escape(settings.support_handle)}."
               if settings.support_handle else "")
    caption = (
        f"{intro}\n\n"
        f"Pay {amt}via UPI to <b>{upi}</b> — or scan the QR below.\n"
        f"Reference: <b>{html.escape(ref)}</b>\n\n"
        "Then tap <b>✅ I've paid</b> — we'll confirm and switch you on (usually within a few hours)."
        f"{support}"
    )
    kb = {"inline_keyboard": [[{"text": "✅ I've paid", "callback_data": f"pay:paid:{pid}"}]]}

    qr = _qr_bytes(settings.upi_qr)
    sent = False
    if qr:
        sent = await telegram.send_photo(qr, caption=caption, chat_id=chat_id, reply_markup=kb)
    if not sent:
        await telegram.send(caption, chat_id=chat_id, reply_markup=kb)
    return pid


async def prompt_pay_region(chat_id: int, acct: dict, *, intro: str) -> None:
    """Ask where the user wants to pay BEFORE showing any QR. Singapore → PayNow; India → UPI.
    The matching instructions (and the pending `payments` row) are created when they tap a region
    (telegram._handle_pay_cb → send_pay_prompt / send_upi_prompt). Shared by onboarding + renewals."""
    kb = {"inline_keyboard": [
        [{"text": "🇸🇬 Singapore — PayNow", "callback_data": "pay:rgn:sg"}],
        [{"text": "🇮🇳 India — UPI", "callback_data": "pay:rgn:in"}],
    ]}
    await telegram.send(f"{intro}\n\nWhere would you like to pay?", chat_id=chat_id, reply_markup=kb)


async def _to_payment(chat_id: int, acct: dict) -> None:
    """Billing ON: park the account `pending_payment` and ask which region they'll pay from."""
    await accounts.start_pending_payment(chat_id)
    await prompt_pay_region(chat_id, acct, intro=f"<b>Last step — subscribe for {_price_str()}/month.</b>")
