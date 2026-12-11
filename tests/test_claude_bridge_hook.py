"""The Mac-side hook (claude_bridge/hook/telegram_bridge.py): transcript parsing, trimming, and the
stop/notification flows against a stubbed server. No network, no real secrets."""
import importlib.util
import io
import json
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "claude_bridge" / "hook" / "telegram_bridge.py"
spec = importlib.util.spec_from_file_location("telegram_bridge_hook", SRC)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)


def row(role, *blocks, **extra):
    return json.dumps({"type": role, "message": {"role": role, "content": list(blocks)}, **extra})


def text(t):
    return {"type": "text", "text": t}


TOOL_USE = {"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}
TOOL_RESULT = {"type": "tool_result", "tool_use_id": "t1", "content": "ok"}


def transcript(tmp_path, *lines):
    p = tmp_path / "t.jsonl"
    p.write_text("\n".join(lines))
    return str(p)


# ---------- last_assistant_text ----------

def test_takes_only_the_final_answer_after_the_last_tool_result(tmp_path):
    p = transcript(tmp_path,
                   row("user", text("do it")),
                   row("assistant", text("Working on it.")),
                   row("assistant", TOOL_USE),
                   row("user", TOOL_RESULT),
                   json.dumps({"type": "ai-title", "aiTitle": "x"}),     # bookkeeping rows are skipped
                   row("assistant", {"type": "thinking", "thinking": "hmm"}),
                   row("assistant", text("Done. Add rate limiting?")))
    assert hook.last_assistant_text(p) == "Done. Add rate limiting?"


def test_joins_several_trailing_text_blocks_in_order(tmp_path):
    p = transcript(tmp_path, row("user", text("q")),
                   row("assistant", text("Part one.")), row("assistant", text("Part two.")))
    assert hook.last_assistant_text(p) == "Part one.\n\nPart two."


def test_ignores_sidechain_and_missing_file(tmp_path):
    p = transcript(tmp_path, row("user", text("q")), row("assistant", text("main")),
                   row("assistant", text("subagent chatter"), isSidechain=True))
    assert hook.last_assistant_text(p) == "main"
    assert hook.last_assistant_text(str(tmp_path / "nope.jsonl")) == ""
    assert hook.last_assistant_text(None) == ""


def test_trim_keeps_the_end():
    out = hook.trim("a" * 10_000 + "THE QUESTION?", limit=100)
    assert len(out) == 100 and out.startswith("…") and out.endswith("THE QUESTION?")
    assert hook.trim("  short  ") == "short"


# ---------- flows ----------

class FakeServer:
    def __init__(self, replies=()):
        self.replies = list(replies)      # items returned by successive polls: None => 204
        self.notified = []
        self.polls = 0
        self.notify_status = 200
        self.health_status = 200
        self.reply_status = None

    def http(self, method, base, path, secret=None, body=None, timeout=0):
        if path == "/health":
            return self.health_status, {"ok": True}
        if path == "/notify":
            assert secret == "s3cret"
            self.notified.append(body)
            return self.notify_status, {"ok": True}
        if path.startswith("/reply/"):
            assert secret == "s3cret"
            self.polls += 1
            if self.reply_status:
                return self.reply_status, None
            item = self.replies.pop(0) if self.replies else None
            return (200, item) if item else (204, None)
        raise AssertionError(path)


@pytest.fixture
def run(monkeypatch, tmp_path, capsys):
    cfg = tmp_path / "cfg.env"
    cfg.write_text("BRIDGE_BASE_URL=https://example.test/claude\nBRIDGE_SHARED_SECRET=s3cret\n")
    monkeypatch.setattr(hook, "CONFIG_PATH", cfg)
    monkeypatch.setattr(hook, "DISABLE_PATH", tmp_path / "off")
    monkeypatch.setattr(hook, "LOG_PATH", tmp_path / "log")
    monkeypatch.setattr(hook, "MODE_PATH", tmp_path / "mode")
    monkeypatch.setattr(hook, "LOCK_DIR", tmp_path / "state")
    monkeypatch.setattr(hook, "idle_seconds", lambda: 1000.0)      # away, unless a test says otherwise
    monkeypatch.setattr(hook, "is_headless", lambda: False)
    monkeypatch.setattr(hook, "POLL_INTERVAL_S", 0)
    monkeypatch.setattr(hook.time, "sleep", lambda _s: None)
    monkeypatch.delenv("BRIDGE_BASE_URL", raising=False)
    monkeypatch.delenv("BRIDGE_SHARED_SECRET", raising=False)
    monkeypatch.setattr(hook, "project_and_branch", lambda cwd: ("api-server", "feat/auth"))

    def _run(server, mode="stop", **payload):
        monkeypatch.setattr(hook, "http", server.http)
        payload = {"session_id": "sess-1", "cwd": str(tmp_path), "last_assistant_message": "All done?",
                   **payload}
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
        code = hook.main(["x", mode])
        captured = capsys.readouterr()
        _run.err = captured.err
        return code, captured.out
    _run.tmp = tmp_path
    return _run


def test_reply_makes_claude_continue(run):
    srv = FakeServer(replies=[None, None, {"kind": "message", "text": "yes, add rate limiting"}])
    code, out = run(srv)
    assert code == 0 and srv.polls == 3
    assert json.loads(out) == {"decision": "block",
                               "reason": "The user replied from Telegram: yes, add rate limiting"}
    assert srv.notified == [{"session_id": "sess-1", "project": "api-server", "branch": "feat/auth",
                             "kind": "stop", "message": "All done?"}]


def test_local_lets_claude_stop_normally(run):
    code, out = run(FakeServer(replies=[{"kind": "local", "text": ""}]))
    assert code == 0 and out == ""


def test_falls_back_to_the_transcript_when_no_last_message_field(run):
    p = run.tmp / "t.jsonl"
    p.write_text("\n".join([row("user", text("q")), row("assistant", text("From the transcript."))]))
    srv = FakeServer(replies=[{"kind": "local", "text": ""}])
    run(srv, last_assistant_message="", transcript_path=str(p))
    assert srv.notified[0]["message"] == "From the transcript."


def test_long_messages_are_trimmed_before_sending(run):
    srv = FakeServer(replies=[{"kind": "local", "text": ""}])
    run(srv, last_assistant_message="x" * 9000 + "END")
    sent = srv.notified[0]["message"]
    assert len(sent) == hook.MAX_MESSAGE_CHARS and sent.endswith("END")


def test_gives_up_quietly_when_nobody_replies(run, monkeypatch):
    monkeypatch.setattr(hook, "MAX_WAIT_S", -1)
    code, out = run(FakeServer())
    assert (code, out) == (0, "")


@pytest.mark.parametrize("attr,value", [("notify_status", 502), ("health_status", 503)])
def test_server_trouble_never_blocks_claude(run, monkeypatch, attr, value):
    monkeypatch.setattr(hook, "WAKE_TIMEOUT_S", -1)
    srv = FakeServer()
    setattr(srv, attr, value)
    code, out = run(srv)
    assert (code, out) == (0, "") and srv.polls == 0


def test_bad_secret_stops_polling_at_once(run):
    srv = FakeServer()
    srv.reply_status = 401
    code, out = run(srv)
    assert (code, out) == (0, "") and srv.polls == 1


def test_persistent_poll_errors_give_up(run, monkeypatch):
    monkeypatch.setattr(hook, "MAX_POLL_FAILURES", 4)
    srv = FakeServer()
    srv.reply_status = 500
    code, out = run(srv)
    assert (code, out) == (0, "") and srv.polls == 4


def test_kill_switch_and_missing_config_do_nothing(run, monkeypatch):
    (run.tmp / "off").write_text("")
    srv = FakeServer()
    assert run(srv) == (0, "") and srv.notified == []
    (run.tmp / "off").unlink()
    monkeypatch.setattr(hook, "CONFIG_PATH", run.tmp / "missing.env")
    assert run(srv) == (0, "") and srv.notified == []


def test_exceptions_are_swallowed(run, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(hook, "wake_server", boom)
    assert run(FakeServer()) == (0, "")


def test_notification_only_for_permission_prompts_and_never_polls(run):
    srv = FakeServer()
    code, out = run(srv, mode="notification", notification_type="idle_prompt")
    assert (code, out) == (0, "") and srv.notified == []
    code, out = run(srv, mode="notification", notification_type="permission_prompt",
                    message="Claude needs permission to use Bash")
    assert (code, out) == (0, "") and srv.polls == 0
    assert srv.notified[0]["kind"] == "notification" and srv.notified[0]["project"] == "api-server"


# ---------- modes, presence, headless ----------

def test_auto_mode_stays_quiet_while_you_are_at_the_keyboard(run, monkeypatch):
    monkeypatch.setattr(hook, "idle_seconds", lambda: 30.0)       # < 180s default threshold
    srv = FakeServer()
    assert run(srv) == (0, "") and srv.notified == [] and srv.polls == 0
    assert run(srv, mode="notification", notification_type="permission_prompt") == (0, "")
    assert srv.notified == []


def test_auto_mode_notifies_once_idle_past_the_threshold(run, monkeypatch):
    monkeypatch.setattr(hook, "idle_seconds", lambda: 181.0)
    srv = FakeServer(replies=[{"kind": "local", "text": ""}])
    run(srv)
    assert len(srv.notified) == 1


def test_idle_threshold_is_configurable(run, monkeypatch):
    (run.tmp / "cfg.env").write_text(
        "BRIDGE_BASE_URL=https://example.test/claude\nBRIDGE_SHARED_SECRET=s3cret\nBRIDGE_IDLE_SECONDS=20\n")
    monkeypatch.setattr(hook, "idle_seconds", lambda: 30.0)
    srv = FakeServer(replies=[{"kind": "local", "text": ""}])
    run(srv)
    assert len(srv.notified) == 1


def test_unreadable_idle_time_errs_towards_notifying(run, monkeypatch):
    monkeypatch.setattr(hook, "idle_seconds", lambda: None)
    srv = FakeServer(replies=[{"kind": "local", "text": ""}])
    run(srv)
    assert len(srv.notified) == 1


def test_auto_mode_stops_waiting_when_you_come_back(run, monkeypatch):
    idles = iter([1000.0, 1000.0, 0.5])    # away at start, then input at the keyboard
    monkeypatch.setattr(hook, "idle_seconds", lambda: next(idles, 0.5))
    srv = FakeServer(replies=[None, None, None, None, {"kind": "message", "text": "too late"}])
    code, out = run(srv)
    assert (code, out) == (0, "") and srv.polls == 2   # gave up as soon as input was seen


def test_away_mode_always_notifies_and_keeps_waiting(run, monkeypatch):
    (run.tmp / "mode").write_text("away\n")
    monkeypatch.setattr(hook, "idle_seconds", lambda: 0.5)   # you're right there, but forced away
    srv = FakeServer(replies=[None, None, {"kind": "message", "text": "ok go"}])
    code, out = run(srv)
    assert json.loads(out)["reason"].endswith("ok go") and srv.polls == 3


def test_off_mode_and_legacy_disable_file(run):
    srv = FakeServer()
    (run.tmp / "mode").write_text("off\n")
    assert run(srv) == (0, "") and srv.notified == []
    (run.tmp / "mode").write_text("away\n")
    (run.tmp / "off").write_text("")                 # the old kill switch still wins
    assert run(srv) == (0, "") and srv.notified == []


def test_headless_claude_p_runs_are_skipped_in_every_mode(run, monkeypatch):
    monkeypatch.setattr(hook, "is_headless", lambda: True)
    (run.tmp / "mode").write_text("away\n")
    srv = FakeServer()
    assert run(srv) == (0, "") and srv.notified == [] and srv.polls == 0


def test_mode_command_sets_reads_and_clears_legacy_switch(run, capsys):
    (run.tmp / "off").write_text("")
    assert hook.main(["x", "mode", "away"]) == 0
    assert (run.tmp / "mode").read_text().strip() == "away" and not (run.tmp / "off").exists()
    assert "mode: away" in capsys.readouterr().out
    assert hook.main(["x", "mode"]) == 0 and "mode: away" in capsys.readouterr().out
    assert hook.main(["x", "mode", "bogus"]) == 1


def test_is_headless_reads_the_nearest_claude_ancestor(monkeypatch):
    """Drive the real function with a fake process table."""
    table = {  # pid -> (ppid, comm, args)
        100: (200, "/usr/bin/python3", "python3 telegram_bridge.py stop"),
        200: (300, "/bin/sh", "sh -c hook"),
        300: (1, "/Users/x/.local/bin/claude", "/Users/x/.local/bin/claude -p do the thing"),
    }
    monkeypatch.setattr(hook.os, "getppid", lambda: 100)

    class R:
        def __init__(self, out): self.stdout = out

    def fake_run(cmd, **kw):
        field, pid = cmd[2], int(cmd[4])
        ppid, comm, args = table[pid]
        return R({"ppid=": str(ppid), "comm=": comm, "args=": args}[field])
    monkeypatch.setattr(hook.subprocess, "run", fake_run)
    assert hook.is_headless() is True
    for args in ("/Users/x/.local/bin/claude --output-format stream-json --verbose",
                 "/Users/x/.local/bin/claude"):
        table[300] = (1, "/Users/x/.local/bin/claude", args)
        assert hook.is_headless() is False        # VS Code / terminal sessions have no -p
    table[300] = (1, "/Users/x/.local/bin/claude", "/Users/x/.local/bin/claude --print hi")
    assert hook.is_headless() is True


# ---------- stop-async (asyncRewake): the turn ends at once, a reply wakes Claude ----------

def test_async_reply_wakes_claude_via_exit_2_and_stderr(run):
    srv = FakeServer(replies=[None, {"kind": "message", "text": "yes, add rate limiting"}])
    code, out = run(srv, mode="stop-async")
    assert code == 2 and out == ""
    assert run.err.strip() == "The user replied from Telegram: yes, add rate limiting"


@pytest.mark.parametrize("reply", [{"kind": "local", "text": ""}, None])
def test_async_local_or_no_reply_exits_quietly(run, monkeypatch, reply):
    if reply is None:
        monkeypatch.setattr(hook, "MAX_WAIT_S", -1)
    code, out = run(FakeServer(replies=[reply] if reply else []), mode="stop-async")
    assert (code, out, run.err) == (0, "", "")


def test_async_failures_never_wake_claude(run):
    srv = FakeServer()
    srv.reply_status = 401
    assert run(srv, mode="stop-async")[0] == 0


def test_async_lock_is_released_when_done(run):
    run(FakeServer(replies=[{"kind": "local", "text": ""}]), mode="stop-async")
    assert list((run.tmp / "state").glob("*.lock")) == []


def test_a_newer_wait_supersedes_the_older_poller(run, monkeypatch):
    """Two Stops for the same session: only the newest keeps polling."""
    srv = FakeServer(replies=[None, None, None])
    calls = {"n": 0}
    real_http = srv.http

    def http_then_steal(method, base, path, secret=None, body=None, timeout=0):
        if path.startswith("/reply/"):
            calls["n"] += 1
            if calls["n"] == 1:                       # a second wait starts while we poll
                hook.take_lock("sess-1")
        return real_http(method, base, path, secret, body, timeout)
    srv.http = http_then_steal
    code, out = run(srv, mode="stop-async")
    assert (code, out) == (0, "") and calls["n"] == 1   # noticed on the next loop, stopped polling


def test_typing_a_prompt_cancels_the_background_wait(run):
    srv = FakeServer(replies=[None] * 50)
    polls = {"n": 0}
    real_http = srv.http

    def http_then_prompt(method, base, path, secret=None, body=None, timeout=0):
        if path.startswith("/reply/"):
            polls["n"] += 1
            if polls["n"] == 2:                        # the user types in the session
                import io, sys
                sys.stdin = io.StringIO(json.dumps({"session_id": "sess-1"}))
                assert hook.main(["x", "prompt"]) == 0
        return real_http(method, base, path, secret, body, timeout)
    srv.http = http_then_prompt
    code, out = run(srv, mode="stop-async")
    assert (code, out) == (0, "") and polls["n"] == 2


def test_prompt_hook_is_silent_even_with_no_lock_or_config(run, monkeypatch, capsys):
    monkeypatch.setattr(hook, "CONFIG_PATH", run.tmp / "missing.env")
    (run.tmp / "mode").write_text("off\n")
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"session_id": "never-seen"})))
    assert hook.main(["x", "prompt"]) == 0
    cap = capsys.readouterr()
    assert (cap.out, cap.err) == ("", "")
