"""Screening questions: matching saved answers, and asking the owner for
missing ones over Telegram (2026-10-01).

Answers are NEVER guessed. When a form has a required question with no saved
answer, the applier stops (ApplyResult.needs_answers, a list of
{"text", "kind", "options"}), and `request_answers` sends the owner one
Telegram message per question:

- "choice"/"select" questions get their real options as buttons
  (callback `aa_q:<qid>:<index>`, handled in autoapply/telegram_bridge.py);
- "number"/"text" questions are a force-reply message — the owner just
  replies to it (routed by todo_bot/main.py before to-do handling).

Each answer is saved under the question's normalized text, so the same
LinkedIn question ("How many years of work experience do you have with
Python (Programming Language)?") is answered once and reused for every later
application. Short keyword answers (`/autoapply answer sponsorship=Yes`) still
work and match any question containing the keyword. Once every question an
application was waiting on has an answer, it is re-queued automatically.

This replaced `/autoapply answer k=v` + `/autoapply retry <id>` as the main
flow — the owner had to retype each question's keyword and then retry by id.
"""
from __future__ import annotations

import hashlib
import logging
import re

logger = logging.getLogger(__name__)

MAX_BUTTON_OPTIONS = 12   # beyond this (e.g. a country list) ask for a typed reply
BUTTON_LABEL_CHARS = 40

# Contact/location fields answered from the profile — EXACT label match only:
# a keyword match on "city" would also answer "willing to relocate to another
# city?" with "Singapore".
PROFILE_FIELDS = {
    "city": "city",
    "location (city)": "city",
    "country": "country",
    "postal code": "zip_code",
    "zip code": "zip_code",
    "zip": "zip_code",
}


def normalize(text: str) -> str:
    """Canonical key for a question: lowercased, single-spaced, without the
    trailing required-marker "*" or "?"."""
    t = re.sub(r"\s+", " ", (text or "").strip().lower())
    t = re.sub(r"[\s*?:]+$", "", t)
    return t


def question_id(key: str) -> str:
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]


def find_answer(question_text: str, answers: dict[str, str], profile=None) -> str | None:
    """The saved answer for a question: an exact (normalized) question match
    first, then the longest keyword contained in the question, then exact
    profile fields (city/country/postal code)."""
    q = normalize(question_text)
    if not q:
        return None
    norm = {normalize(k): v for k, v in (answers or {}).items() if v not in (None, "")}
    if q in norm:
        return str(norm[q])
    keyword_hits = [k for k in norm if k and k in q]
    if keyword_hits:
        return str(norm[max(keyword_hits, key=len)])
    if profile is not None and q in PROFILE_FIELDS:
        value = getattr(profile, PROFILE_FIELDS[q], "") or ""
        return value or None
    return None


def valid_answer(kind: str, answer: str, options: list[str] | None = None) -> str | None:
    """Return an error message if `answer` doesn't fit the question, else None."""
    answer = (answer or "").strip()
    if not answer:
        return "The answer can't be empty."
    if kind == "number" and not re.fullmatch(r"\d+(\.\d+)?", answer):
        return "This question needs a number (e.g. 3)."
    if kind in ("choice", "select") and options:
        if answer.lower() not in {o.lower() for o in options}:
            return "Pick one of: " + ", ".join(options[:MAX_BUTTON_OPTIONS])
    if kind == "multi" and options:
        known = {o.lower() for o in options}
        if answer.lower() not in known and not all(
                p.strip().lower() in known for p in re.split(r"[;,]", answer) if p.strip()):
            return "Pick from: " + ", ".join(options[:MAX_BUTTON_OPTIONS]) + " (several: comma-separated)"
    return None


def _prompt(question: dict, qid: str, job_label: str, previous: str | None, esc):
    """(text, reply_markup) for one question."""
    kind, options = question.get("kind") or "text", question.get("options") or []
    lines = [f"❓ <b>{esc(question['text'])}</b>", f"<i>for {esc(job_label)}</i>"]
    if previous:
        lines.append(f"⚠️ The saved answer “{esc(previous)}” wasn't accepted by the form — "
                     "send the right one.")
    if kind in ("choice", "select", "multi") and 0 < len(options) <= MAX_BUTTON_OPTIONS:
        buttons = [{"text": o[:BUTTON_LABEL_CHARS], "callback_data": f"aa_q:{qid}:{i}"}
                   for i, o in enumerate(options)]
        rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
        if kind == "multi":
            # Pick-several (Indeed checkboxes): a tap picks one; a reply can list several.
            lines.append("Tap one — or reply with several, comma-separated.")
            kb = {"inline_keyboard": rows}
            return "\n".join(lines), kb
        return "\n".join(lines), {"inline_keyboard": rows}
    hint = {"number": "Reply with a number (e.g. 3)."}.get(kind, "Reply to this message with your answer.")
    if kind in ("choice", "select") and options:
        hint = "Reply with one of: " + ", ".join(options[:20])
    lines.append(hint)
    return "\n".join(lines), {"force_reply": True,
                              "input_field_placeholder": "e.g. 3" if kind == "number" else "Your answer"}


def request_answers(call_async, app_id: int, job_label: str, questions: list[dict]) -> int:
    """Record which questions application `app_id` waits on, and ask the
    owner each one in Telegram. Returns how many prompts were sent. A
    question already prompted and still unanswered isn't asked twice."""
    from autoapply import db as aa_db
    from autoapply import telegram as todo_telegram
    from autoapply.config import settings as aa_settings

    chat_id = aa_settings.owner_chat_id
    esc = todo_telegram.html_escape
    answers = call_async(aa_db.get_screening_answers())
    keys, sent = [], 0
    to_prompt: list[tuple[dict, str, str | None]] = []
    for q in questions:
        key = normalize(q.get("text", ""))
        if not key:
            continue
        keys.append(key)
        previous = find_answer(q["text"], answers)  # saved, but the form still asked
        # A rejected answer is remembered on the question (not deleted — it may
        # be a keyword answer that's right for other questions), and the
        # application only re-queues once a DIFFERENT answer is saved.
        doc, created = call_async(aa_db.upsert_screening_question(
            key, q["text"], q.get("kind") or "text", q.get("options") or [], rejected=previous))
        if created or previous is not None or not doc.get("prompt_message_id"):
            to_prompt.append((q, doc["_id"], previous))
    call_async(aa_db.set_application_questions(app_id, keys))
    if not chat_id:
        logger.warning("No owner chat id configured — can't ask screening questions")
        return 0
    try:
        header = (f"<b>Answers needed</b> (#{app_id}) — {esc(job_label)}\n"
                  f"Nothing was submitted. {len(keys)} question(s) below — tap an option or "
                  f"reply to the message. It re-queues by itself once all are answered, and "
                  f"each answer is saved for future applications.")
        if not to_prompt:
            header += "\n(These questions were already asked above — answer those messages.)"
        call_async(todo_telegram.send_message(chat_id, header, parse_mode="HTML"))
        for q, qid, previous in to_prompt:
            text, markup = _prompt(q, qid, job_label, previous, esc)
            resp = call_async(todo_telegram.send_message(chat_id, text, reply_markup=markup,
                                                         parse_mode="HTML"))
            message_id = ((resp or {}).get("result") or {}).get("message_id")
            if message_id:
                call_async(aa_db.set_question_prompt(qid, message_id))
            sent += 1
    except Exception:
        logger.warning("Couldn't send screening questions for #%s", app_id, exc_info=True)
    return sent


def is_answered(question_doc: dict, answers: dict[str, str], profile=None) -> bool:
    answer = find_answer(question_doc.get("text", ""), answers, profile)
    return answer is not None and answer != question_doc.get("rejected")
