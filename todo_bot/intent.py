"""Intent parsing: transcript + current list -> validated structured operations.

This is the crux module. It builds a prompt from the user's current list (each
item tagged with its short stable id) plus the transcript, calls the Groq LLM
constrained to JSON, and validates the result against a pydantic schema.
"""
from __future__ import annotations

import json
import logging
from datetime import date
from typing import Any, Literal, Optional, Union

from groq import AsyncGroq
from pydantic import BaseModel, Field, ValidationError

from todo_bot.config import settings

log = logging.getLogger(__name__)

_client: AsyncGroq | None = None


def _groq() -> AsyncGroq:
    global _client
    if _client is None:
        _client = AsyncGroq(api_key=settings.groq_api_key)
    return _client


# --------------------------------------------------------------------------- #
# Operation schema
# --------------------------------------------------------------------------- #

Priority = Literal["low", "normal", "high"]


class AddOp(BaseModel):
    action: Literal["add"]
    text: str
    due: Optional[str] = None
    priority: Priority = "normal"
    tags: list[str] = Field(default_factory=list)


class CompleteOp(BaseModel):
    action: Literal["complete"]
    target_sid: str


class UncompleteOp(BaseModel):
    action: Literal["uncomplete"]
    target_sid: str


class EditOp(BaseModel):
    action: Literal["edit"]
    target_sid: str
    text: Optional[str] = None
    due: Optional[str] = None
    priority: Optional[Priority] = None


class DeleteOp(BaseModel):
    action: Literal["delete"]
    target_sid: str


class ReorderOp(BaseModel):
    action: Literal["reorder"]
    target_sid: str
    # "top" | "bottom" | {"before": "sid"} | {"after": "sid"}
    position: Union[Literal["top", "bottom"], dict[str, str]]


class ClearDoneOp(BaseModel):
    action: Literal["clear_done"]


class ListOp(BaseModel):
    action: Literal["list"]


class AddHabitOp(BaseModel):
    action: Literal["add_habit"]
    name: str


class RemoveHabitOp(BaseModel):
    action: Literal["remove_habit"]
    target_hid: str


class CheckHabitOp(BaseModel):
    action: Literal["check_habit"]
    target_hid: str


class UncheckHabitOp(BaseModel):
    action: Literal["uncheck_habit"]
    target_hid: str


Operation = Union[
    AddOp,
    CompleteOp,
    UncompleteOp,
    EditOp,
    DeleteOp,
    ReorderOp,
    ClearDoneOp,
    ListOp,
    AddHabitOp,
    RemoveHabitOp,
    CheckHabitOp,
    UncheckHabitOp,
]


class IntentResult(BaseModel):
    operations: list[Operation] = Field(default_factory=list)
    needs_clarification: bool = False
    clarification_question: Optional[str] = None
    reply: str = ""


# --------------------------------------------------------------------------- #
# Prompt
# --------------------------------------------------------------------------- #

SYSTEM_PROMPT = """\
You convert a user's natural-language note about their personal to-do list into \
a strict JSON object describing list operations. Output JSON ONLY — no markdown \
fences, no prose, no commentary.

The JSON object has exactly these keys:
- "operations": an array of operation objects (may be empty).
- "needs_clarification": boolean.
- "clarification_question": string or null.
- "reply": a short, concrete natural-language summary of what you did.

Allowed operation objects:
- {"action": "add", "text": "...", "due": "YYYY-MM-DD"|null, "priority": "low"|"normal"|"high", "tags": [..]}
- {"action": "complete", "target_sid": "<sid>"}
- {"action": "uncomplete", "target_sid": "<sid>"}
- {"action": "edit", "target_sid": "<sid>", "text": "...", "due": "YYYY-MM-DD"|null, "priority": "low"|"normal"|"high"}
- {"action": "delete", "target_sid": "<sid>"}
- {"action": "reorder", "target_sid": "<sid>", "position": "top"|"bottom"|{"before":"<sid>"}|{"after":"<sid>"}}
- {"action": "clear_done"}
- {"action": "list"}
- {"action": "add_habit", "name": "..."}
- {"action": "remove_habit", "target_hid": "<hid>"}
- {"action": "check_habit", "target_hid": "<hid>"}
- {"action": "uncheck_habit", "target_hid": "<hid>"}

For "add", only "text" is required; "due", "priority", and "tags" are optional.
For "edit", include only the fields that change. The "text" you provide REPLACES the
task's entire text, so it must be the COMPLETE corrected task — never a fragment.

RULES:
- Reference resolution: the user refers to tasks EITHER by description ("the milk \
one") OR by the position number shown in the CURRENT LIST ("item 3", "number 5", \
"the third one", "the last one"). Each open task line begins with its position \
number. Map the reference to the sid on that row. Only ever output sids that appear \
in the CURRENT LIST. Never invent a sid. The "pos" number is only for resolving \
references — never put it in "target_sid".
- If a reference is ambiguous (matches several items, or matches none clearly), do \
NOT guess. Set "needs_clarification": true, put a single specific question in \
"clarification_question", and return an EMPTY "operations" array.
- Partial corrections: when the user fixes only part of a task — e.g. "X not Y", \
"it's X not Y", "change Y to X", "should say X", often correcting a mis-heard word — \
apply that change to the task's EXISTING text and output the full corrected text in \
"edit". Example: task "fix recall board scheduling issue" + note "bot not board" → \
edit text "fix recall bot scheduling issue". Never set the text to just the fragment \
("bot not board").
- A single note may contain several instructions — emit one operation per \
instruction, in the order spoken.
- Treat anything that isn't clearly a complete/uncomplete/edit/delete/reorder/clear \
/list/undo/habit request as an "add" (a TASK).

HABITS vs TASKS - read this carefully, the default is TASK:
- A TASK is done once and then gone ("buy milk", "call the landlord"). A HABIT is \
something the user wants to repeat EVERY DAY and track ("meditate", "workout").
- Only emit "add_habit" when the note EXPLICITLY signals repetition: the word \
"habit", or "every day", "each day", "daily", "routine". Without one of those \
signals it is an "add" TASK, even if it sounds like a healthy routine. \
"add go to the gym" -> TASK. "add going to the gym as a daily habit" -> add_habit.
- For "add_habit", "name" is the bare habit, with the recurrence words stripped: \
"add a habit to meditate every morning" -> name "meditate".
- Emit "check_habit" when the user says they DID something that clearly matches a \
row in CURRENT HABITS ("did my workout", "meditated today", "finished my reading"). \
Use "uncheck_habit" to undo that ("I didn't actually work out").
- If a reference matches BOTH an open task and a habit, prefer the TASK - tasks are \
the more common case and the user can tap the habit card instead.
- Only ever output hids that appear in CURRENT HABITS. Never invent one. Never put \
an hid in "target_sid" or a sid in "target_hid".
- "remove_habit" only for an explicit request to stop tracking a habit ("remove the \
meditate habit", "stop tracking reading"). Never infer it from a missed day.
- Resolve relative dates ("tomorrow", "by Friday", "next week") against TODAY and \
the user's TIMEZONE given below. Output "due" strictly as YYYY-MM-DD.
- If the user asks to undo, emit no operations and set reply to indicate undo (the \
host handles undo separately).
- Keep "reply" short and concrete, e.g. "Added 'buy milk' and marked 'dentist' done."
"""


def render_list(tasks: list[dict[str, Any]]) -> str:
    """Render tasks as `pos | sid | status | text (due, priority)` lines.

    Open tasks get a 1-based position number that matches the numbered list the
    user sees in replies, so positional references ("item 3", "the last one")
    resolve to the right sid. Done tasks aren't in the numbered display, so they
    get `-` for position.
    """
    if not tasks:
        return "(the list is empty)"
    lines = []
    pos = 0
    for t in tasks:
        meta = []
        if t.get("due"):
            meta.append(f"due {t['due']}")
        if t.get("priority") and t["priority"] != "normal":
            meta.append(t["priority"])
        suffix = f" ({', '.join(meta)})" if meta else ""
        if t["status"] == "open":
            pos += 1
            num = str(pos)
        else:
            num = "-"
        lines.append(f"{num} | {t['sid']} | {t['status']} | {t['text']}{suffix}")
    return "\n".join(lines)


def render_date_reference(today: date, days: int = 14) -> str:
    """An explicit date↔weekday lookup table.

    LLMs are unreliable at date arithmetic (counting forward to "Friday"), so we
    hand them the answer: each of the next `days` dates with its weekday name.
    The model resolves relative dates by lookup, not by counting.
    """
    from datetime import timedelta

    lines = [f"- {today.isoformat()} = {today.strftime('%A')} (today)"]
    for i in range(1, days + 1):
        d = today + timedelta(days=i)
        lines.append(f"- {d.isoformat()} = {d.strftime('%A')}" + (" (tomorrow)" if i == 1 else ""))
    return "\n".join(lines)


def render_habits(habits: list[dict[str, Any]], done: set[str] | None = None) -> str:
    if not habits:
        return "(no habits)"
    done = done or set()
    return "\n".join(
        f"{i} | {h['hid']} | {'done today' if h['hid'] in done else 'not yet today'} | {h['name']}"
        for i, h in enumerate(habits, 1)
    )


# Injected when the bot has just asked "What's the habit?" and this note is the
# answer. Without it the note gets read under the normal TASK-by-default bias and
# a reply like "medicine, reading, exercise" becomes three tasks.
HABIT_BIAS_NOTE = """\
CONTEXT: the bot just asked the user "What's the habit?" and this note is their \
answer. So for THIS note only, the default flips: an unqualified add is a HABIT, \
not a task - emit "add_habit", and do not emit any "add" TASK operation. The note \
may name SEVERAL habits ("medicine 1, medicine 2, reading and exercise") - emit one \
"add_habit" per habit named. A bare phrase with no verb ("read 20 pages") is a \
single habit name. Strip any framing off the names: "Hi, I want to add a couple of \
habits. First add medicine 1, then reading" -> add_habit "medicine 1", add_habit \
"reading". Each "name" must be the bare habit, a few words at most - never a whole \
sentence. If the note is not about adding habits at all, handle it normally.
"""


def build_user_prompt(
    transcript: str,
    tasks: list[dict[str, Any]],
    today: date,
    tz: str,
    habits: list[dict[str, Any]] | None = None,
    habits_done: set[str] | None = None,
    habit_bias: bool = False,
) -> str:
    return (
        f"TODAY: {today.isoformat()} ({today.strftime('%A')})\n"
        f"TIMEZONE: {tz}\n\n"
        + (f"{HABIT_BIAS_NOTE}\n" if habit_bias else "")
        + f"DATE REFERENCE (resolve relative dates by looking up the exact date here, "
        f"do not count days yourself):\n{render_date_reference(today)}\n\n"
        f"CURRENT LIST (pos | sid | status | text):\n{render_list(tasks)}\n\n"
        f"CURRENT HABITS (pos | hid | today | name):\n"
        f"{render_habits(habits or [], habits_done)}\n\n"
        f"USER NOTE:\n{transcript}\n\n"
        f"Return the JSON object now."
    )


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #

def _strip_fences(raw: str) -> str:
    s = raw.strip()
    if s.startswith("```"):
        # Drop the opening fence (optionally ```json) and the trailing fence.
        s = s.split("\n", 1)[1] if "\n" in s else s
        if s.rstrip().endswith("```"):
            s = s.rstrip()[:-3]
    return s.strip()


def parse_result(
    raw: str, valid_sids: set[str], valid_hids: set[str] | None = None
) -> IntentResult:
    """Parse and validate the model output. Raises ValueError on hard failure.

    Operations referencing ids not in `valid_sids` / `valid_hids` are dropped
    defensively - the model is capable of inventing an id that looks plausible, and
    acting on one would hit an unrelated row.
    """
    valid_hids = valid_hids or set()
    cleaned = _strip_fences(raw)
    data = json.loads(cleaned)
    result = IntentResult.model_validate(data)

    # Defensive: never act on a hallucinated sid.
    kept: list[Operation] = []
    for op in result.operations:
        sid = getattr(op, "target_sid", None)
        if sid is not None and sid not in valid_sids:
            log.warning("Dropping op referencing unknown sid %r", sid)
            continue
        hid = getattr(op, "target_hid", None)
        if hid is not None and hid not in valid_hids:
            log.warning("Dropping op referencing unknown hid %r", hid)
            continue
        # A reorder position may reference another sid.
        if isinstance(op, ReorderOp) and isinstance(op.position, dict):
            ref = next(iter(op.position.values()), None)
            if ref not in valid_sids:
                log.warning("Dropping reorder with unknown position ref %r", ref)
                continue
        kept.append(op)
    result.operations = kept
    return result


async def parse_intent(
    transcript: str,
    tasks: list[dict[str, Any]],
    today: date,
    tz: str,
    user_id: int | None = None,
    habits: list[dict[str, Any]] | None = None,
    habits_done: set[str] | None = None,
    habit_bias: bool = False,
) -> IntentResult:
    """Call the LLM and return a validated IntentResult. Retries once on parse failure.

    `habit_bias` flips the TASK-by-default rule for this one call - set it when the
    note is the answer to "What's the habit?".

    Token usage across all attempts is recorded for cost tracking (best-effort).
    """
    from todo_bot import usage  # local import to avoid an import cycle at module load

    habits = habits or []
    valid_sids = {t["sid"] for t in tasks}
    valid_hids = {h["hid"] for h in habits}
    user_prompt = build_user_prompt(
        transcript, tasks, today, tz, habits, habits_done, habit_bias
    )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    # Mutable token tally so it's recorded no matter which path returns.
    tally = {"prompt": 0, "completion": 0}
    try:
        return await _run_llm_loop(messages, valid_sids, tally, valid_hids)
    finally:
        if tally["prompt"] or tally["completion"]:
            try:
                await usage.record_llm(user_id, tally["prompt"], tally["completion"])
            except Exception:  # noqa: BLE001 — never let cost logging break the bot
                log.warning("Failed to record LLM usage", exc_info=True)


async def _run_llm_loop(
    messages: list[dict[str, str]],
    valid_sids: set[str],
    tally: dict[str, int],
    valid_hids: set[str] | None = None,
) -> IntentResult:
    for attempt in range(2):
        resp = await _groq().chat.completions.create(
            model=settings.groq_llm_model,
            messages=messages,
            temperature=settings.llm_temperature,
            response_format={"type": "json_object"},
        )
        u = getattr(resp, "usage", None)
        if u is not None:
            tally["prompt"] += getattr(u, "prompt_tokens", 0) or 0
            tally["completion"] += getattr(u, "completion_tokens", 0) or 0

        raw = resp.choices[0].message.content or ""
        try:
            return parse_result(raw, valid_sids, valid_hids)
        except (json.JSONDecodeError, ValidationError, ValueError) as e:
            log.warning("Intent parse failed (attempt %d): %s", attempt + 1, e)
            if attempt == 0:
                messages.append({"role": "assistant", "content": raw})
                messages.append(
                    {
                        "role": "user",
                        "content": "That was not valid. Respond with ONLY the JSON object "
                        "matching the schema — no markdown, no prose.",
                    }
                )
                continue
            # Give up gracefully.
            return IntentResult(
                needs_clarification=True,
                clarification_question="Sorry, I couldn't understand that. Could you rephrase?",
                reply="",
            )
    # Unreachable, but satisfies type checkers.
    return IntentResult()
