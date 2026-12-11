#!/usr/bin/env python3
"""Claude Code hook: mirror a session to Telegram and let you answer from your phone.

Installed on the Mac as ~/.claude/hooks/telegram_bridge.py (source of truth: this file; copy it
over after editing). Python 3.9 stdlib only, because it runs under /usr/bin/python3.

    telegram_bridge.py stop-async    Stop hook, registered with "asyncRewake": true (the default setup). The
                                     turn ends at once and the UI is free; this keeps polling in the
                                     background. On a reply it writes it to stderr and exits 2, which
                                     wakes Claude (even if the session is idle) with the reply as a
                                     system reminder. "local", a timeout or any failure exits 0 quietly.
    telegram_bridge.py stop          The same, but SYNCHRONOUS: holds the turn open (spinner and all)
                                     and prints {"decision":"block","reason":...}. Kept as a fallback.
    telegram_bridge.py prompt        UserPromptSubmit hook: you typed a prompt in this session, so any
                                     background Telegram wait for it is obsolete and is cancelled.
    telegram_bridge.py notification  Notification hook (permission prompts). Sends a heads-up and
                                     returns at once: a permission can't be approved from Telegram.

    telegram_bridge.py mode [auto|away|off|status]
                                     Show or set the mode (stored in ~/.claude/telegram-bridge.mode):
                                       auto (default)  message only while you're AWAY from the Mac (no
                                                       keyboard/mouse input for BRIDGE_IDLE_SECONDS, 180 by
                                                       default); stop waiting the moment you come back
                                       away            always message and keep waiting (e.g. you're
                                                       watching from elsewhere, or about to leave)
                                       off             never message (same as the old .disabled file)

Headless `claude -p` runs are always skipped: nobody is there to read Telegram, and a script would
sit for up to an hour waiting on a reply.

Server contract: claude_bridge/main.py. Config (BRIDGE_BASE_URL, BRIDGE_SHARED_SECRET,
BRIDGE_IDLE_SECONDS) is read from ~/.claude/telegram-bridge.env, or the environment.

Hard rule: this script must NEVER break or stall Claude by accident, so every failure path ends in
exit 0 with no output (= "let Claude stop normally"). It never exits 2 (that would block the stop).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR", "~/.claude")).expanduser()
CONFIG_PATH = Path(os.environ.get("TELEGRAM_BRIDGE_CONFIG", str(CLAUDE_DIR / "telegram-bridge.env")))
DISABLE_PATH = CLAUDE_DIR / "telegram-bridge.disabled"   # legacy kill switch == mode "off"
MODE_PATH = CLAUDE_DIR / "telegram-bridge.mode"
MODES = ("auto", "away", "off")
DEFAULT_IDLE_SECONDS = 180
LOG_PATH = CLAUDE_DIR / "telegram-bridge.log"
LOCK_DIR = CLAUDE_DIR / "telegram-bridge-state"   # one lock file per session: who is polling for it

POLL_INTERVAL_S = 5
MAX_WAIT_S = 55 * 60          # stay under the hook's own timeout in settings.json (3600s)
WAKE_TIMEOUT_S = 90           # Render's free tier can take ~50s to wake from sleep
MAX_POLL_FAILURES = 60        # ~5 min of consecutive errors (e.g. a Render redeploy) then give up
MAX_MESSAGE_CHARS = 3500      # server truncates at ~4000; this keeps a margin
HTTP_TIMEOUT_S = 20


def log(msg: str) -> None:
    """Append to a small local log. Never put secrets or message bodies in here."""
    try:
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > 200_000:
            LOG_PATH.write_text("")
        with LOG_PATH.open("a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except OSError:
        pass


def load_config() -> dict:
    cfg: dict = {}
    try:
        for line in CONFIG_PATH.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip("'\"")
    except OSError:
        pass
    for k in ("BRIDGE_BASE_URL", "BRIDGE_SHARED_SECRET"):
        if os.environ.get(k):
            cfg[k] = os.environ[k]
    return cfg


# ---------- mode + presence ----------

def get_mode() -> str:
    if DISABLE_PATH.exists():
        return "off"
    try:
        mode = MODE_PATH.read_text().strip().lower()
    except OSError:
        return "auto"
    return mode if mode in MODES else "auto"


def idle_seconds():
    """Seconds since the last keyboard/mouse input on this Mac, or None if it can't be read."""
    try:
        out = subprocess.run(["/usr/sbin/ioreg", "-c", "IOHIDSystem"], capture_output=True,
                             text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', out)
    return int(m.group(1)) / 1e9 if m else None


def user_is_away(threshold: float) -> bool:
    idle = idle_seconds()
    return True if idle is None else idle >= threshold  # can't tell -> err towards notifying


def user_came_back() -> bool:
    """Input since the previous poll: idle is shorter than one poll interval."""
    idle = idle_seconds()
    return idle is not None and idle < POLL_INTERVAL_S + 1


def is_headless() -> bool:
    """True when the nearest `claude` ancestor was started with -p/--print (a script, not a
    session). Interactive sessions, including the VS Code extension's, are launched without it."""
    pid = os.getppid()
    for _ in range(8):
        try:
            comm = subprocess.run(["ps", "-o", "comm=", "-p", str(pid)], capture_output=True,
                                  text=True, timeout=3).stdout.strip()
            if os.path.basename(comm) == "claude":
                args = subprocess.run(["ps", "-o", "args=", "-p", str(pid)], capture_output=True,
                                      text=True, timeout=3).stdout
                return re.search(r"\s(?:-p|--print)(?:\s|$)", args) is not None
            ppid = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True,
                                  text=True, timeout=3).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return False
        if not ppid.isdigit() or int(ppid) <= 1:
            return False
        pid = int(ppid)
    return False


def mode_command(arg: str) -> int:
    arg = (arg or "status").strip().lower()
    if arg in MODES:
        MODE_PATH.write_text(arg + "\n")
        try:
            DISABLE_PATH.unlink()  # the legacy switch would otherwise keep overriding the mode
        except OSError:
            pass
    elif arg != "status":
        print("usage: mode [auto|away|off|status]")
        return 1
    cfg = load_config()
    threshold = _idle_threshold(cfg)
    mode, idle = get_mode(), idle_seconds()
    meaning = {
        "auto": f"Telegram only after {int(threshold)}s without keyboard/mouse input; stops waiting when you're back",
        "away": "Telegram on every turn end, and keeps waiting for your reply",
        "off": "no Telegram messages at all",
    }[mode]
    seen = "unknown" if idle is None else f"{int(idle)}s"
    print(f"Telegram bridge mode: {mode} — {meaning}. (Mac idle right now: {seen})")
    return 0


def _idle_threshold(cfg: dict) -> float:
    try:
        return float(cfg.get("BRIDGE_IDLE_SECONDS") or DEFAULT_IDLE_SECONDS)
    except ValueError:
        return DEFAULT_IDLE_SECONDS


# ---------- one poller per session ----------

def _lock_path(session_id: str) -> Path:
    return LOCK_DIR / (re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)[:100] + ".lock")


def take_lock(session_id: str) -> str:
    """Become THE poller for this session. An older poller notices its token is gone and stops."""
    token = f"{os.getpid()}-{time.time()}"
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    _lock_path(session_id).write_text(token)
    return token


def holds_lock(session_id: str, token: str) -> bool:
    try:
        return _lock_path(session_id).read_text() == token
    except OSError:
        return False


def release_lock(session_id: str, token: str) -> None:
    if holds_lock(session_id, token):
        try:
            _lock_path(session_id).unlink()
        except OSError:
            pass


def run_prompt(payload: dict) -> int:
    try:
        _lock_path(payload["session_id"]).unlink()
    except OSError:
        pass
    return 0


# ---------- HTTP ----------

def http(method: str, base: str, path: str, secret: str | None = None, body: dict | None = None,
         timeout: float = HTTP_TIMEOUT_S):
    """Returns (status, parsed_json_or_None). Raises on network errors only."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    if secret:
        req.add_header("X-Bridge-Secret", secret)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:  # 4xx/5xx still carry a status we want to see
        status, raw = e.code, e.read()
    try:
        return status, (json.loads(raw) if raw else None)
    except ValueError:
        return status, None


def wake_server(base: str) -> bool:
    """Render sleeps when idle; /health needs no auth and wakes it. Retry until it answers."""
    deadline = time.time() + WAKE_TIMEOUT_S
    while True:
        try:
            status, _ = http("GET", base, "/health", timeout=30)
            if status == 200:
                return True
        except (urllib.error.URLError, OSError):
            pass
        if time.time() >= deadline:
            return False
        time.sleep(3)


# ---------- what Claude just said ----------

def last_assistant_text(transcript_path: str | None) -> str:
    """The final answer of the turn: the run of assistant text blocks after the last tool result.
    The transcript is JSONL with one content block per line."""
    if not transcript_path:
        return ""
    try:
        lines = Path(transcript_path).expanduser().read_text().splitlines()
    except OSError:
        return ""
    parts: list = []
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("isSidechain"):
            continue
        role = (row.get("message") or {}).get("role")
        if role == "user":
            break  # a tool result or the user's prompt: everything after it is this turn's answer
        if role != "assistant":
            continue  # bookkeeping rows (titles, request logs, ...)
        content = row["message"].get("content")
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            texts = [b.get("text", "") for b in content if b.get("type") == "text"]
            if texts:
                parts.append("\n".join(texts))
    return "\n\n".join(reversed([p for p in parts if p.strip()])).strip()


def trim(text: str, limit: int = MAX_MESSAGE_CHARS) -> str:
    """Keep the END: the question Claude is asking is nearly always the last thing it says."""
    text = text.strip()
    return text if len(text) <= limit else "…" + text[-(limit - 1):]


def git(cwd: str, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


def project_and_branch(cwd: str):
    root = git(cwd, "rev-parse", "--show-toplevel") or cwd
    branch = git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
    return os.path.basename(root.rstrip("/")) or "unknown", (None if branch in (None, "HEAD") else branch)


# ---------- the two hooks ----------

def send_notify(base: str, secret: str, body: dict) -> bool:
    for attempt in range(3):
        try:
            status, _ = http("POST", base, "/notify", secret, body)
        except (urllib.error.URLError, OSError):
            status = None
        if status == 200:
            return True
        if status == 401:
            log("notify: 401 (BRIDGE_SHARED_SECRET wrong?) - giving up")
            return False
        time.sleep(2 * (attempt + 1))
    log("notify: failed after 3 attempts")
    return False


def wait_for_reply(base: str, secret: str, session_id: str, stop_if_back: bool = False,
                   still_current=None):
    """Poll until a reply arrives. Returns the reply dict, or None to let Claude stop normally
    (no reply in time, server trouble, or - in auto mode - you sat back down at the Mac)."""
    deadline = time.time() + MAX_WAIT_S
    failures = 0
    while time.time() < deadline:
        if still_current is not None and not still_current():
            log("superseded (new prompt or newer wait for this session) - no longer waiting")
            return None
        try:
            status, data = http("GET", base, f"/reply/{session_id}", secret)
        except (urllib.error.URLError, OSError):
            status, data = None, None
        if status == 200 and isinstance(data, dict):
            return data
        if status == 204:
            failures = 0
            if stop_if_back and user_came_back():
                log("user is back at the Mac - no longer waiting")
                return None
        elif status == 401:
            log("poll: 401 - giving up")
            return None
        else:
            failures += 1
            if failures >= MAX_POLL_FAILURES:
                log("poll: too many consecutive failures - giving up")
                return None
        time.sleep(POLL_INTERVAL_S)
    log("poll: no reply before MAX_WAIT_S")
    return None


def run_stop(payload: dict, base: str, secret: str, stop_if_back: bool = False,
             rewake: bool = False) -> int:
    session_id = payload["session_id"]
    cwd = payload.get("cwd") or os.getcwd()
    message = payload.get("last_assistant_message") or ""
    for _ in range(3):  # the transcript can lag the hook by a moment
        if message.strip():
            break
        message = last_assistant_text(payload.get("transcript_path"))
        if not message.strip():
            time.sleep(0.4)
    project, branch = project_and_branch(cwd)

    if not wake_server(base):
        log("server did not wake in time - skipping")
        return 0
    if not send_notify(base, secret, {"session_id": session_id, "project": project, "branch": branch,
                                      "kind": "stop", "message": trim(message)}):
        return 0

    token = take_lock(session_id) if rewake else None
    try:
        reply = wait_for_reply(base, secret, session_id, stop_if_back,
                               (lambda: holds_lock(session_id, token)) if rewake else None)
    finally:
        if rewake:
            release_lock(session_id, token)
    if not reply or reply.get("kind") == "local":
        return 0  # no answer, or "local": you'll handle it at the laptop
    text = (reply.get("text") or "").strip()
    if not text:
        return 0
    # What Claude is told, so say where it came from.
    note = f"The user replied from Telegram: {text}"
    if rewake:
        print(note, file=sys.stderr)   # exit 2 + stderr = wake Claude with this message
        return 2
    print(json.dumps({"decision": "block", "reason": note}))
    return 0


def run_notification(payload: dict, base: str, secret: str) -> int:
    ntype = payload.get("notification_type")
    if ntype and ntype != "permission_prompt":
        return 0  # idle reminders etc. aren't worth a push
    cwd = payload.get("cwd") or os.getcwd()
    project, branch = project_and_branch(cwd)
    if wake_server(base):
        send_notify(base, secret, {"session_id": payload["session_id"], "project": project,
                                   "branch": branch, "kind": "notification",
                                   "message": payload.get("message") or ""})
    return 0


def main(argv: list) -> int:
    mode_arg = argv[1] if len(argv) > 1 else "stop"
    if mode_arg == "mode":
        return mode_command(argv[2] if len(argv) > 2 else "status")
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict) or not payload.get("session_id"):
            return 0
        if mode_arg == "prompt":
            return run_prompt(payload)   # always, whatever the mode: cancels a pending wait
        mode = get_mode()
        if mode == "off":
            return 0
        cfg = load_config()
        base, secret = cfg.get("BRIDGE_BASE_URL"), cfg.get("BRIDGE_SHARED_SECRET")
        if not base or not secret:
            log("not configured (BRIDGE_BASE_URL / BRIDGE_SHARED_SECRET) - skipping")
            return 0
        if is_headless():
            return 0
        if mode == "auto" and not user_is_away(_idle_threshold(cfg)):
            return 0  # you're at the keyboard; Claude's own UI is enough
        if mode_arg == "notification":
            return run_notification(payload, base, secret)
        return run_stop(payload, base, secret, stop_if_back=(mode == "auto"),
                        rewake=(mode_arg == "stop-async"))
    except Exception as e:  # never let a bug here break or stall Claude
        log(f"unexpected {type(e).__name__}: {e}")
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
