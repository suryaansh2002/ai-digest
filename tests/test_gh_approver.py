"""Tests for the co-hosted GitHub PR auto-approver (gh_approver/).

No network: the single GitHub call is stubbed with a fake httpx client, so these
cover URL parsing, account resolution, error classification and the endpoint's
status-code contract.
"""
import json
import os

# Settings are read once at import time, so the key has to exist first. Also pins
# the auth key these tests authenticate with.
os.environ["GH_API_KEY"] = "test-gh-key"

import httpx
import pytest
from fastapi.testclient import TestClient

from gh_approver import accounts as acc
from gh_approver import github as gh
from gh_approver.config import settings as gh_settings
from gh_approver.main import app as gh_app

client = TestClient(gh_app)


# --------------------------------------------------------------------------- #
# fixtures
# --------------------------------------------------------------------------- #

ACCOUNTS_YAML = """
accounts:
  - username: alice
    pat: ghp_alice_token
  - username: Bob-Dev
    pat: ghp_bob_token
"""


@pytest.fixture(autouse=True)
def accounts_file(tmp_path, monkeypatch):
    """Point the loader at a temp accounts file and clear its cache, so no test
    ever reads the committed config/github_accounts.yaml (which holds live PATs)."""
    path = tmp_path / "github_accounts.yaml"
    path.write_text(ACCOUNTS_YAML, encoding="utf-8")
    monkeypatch.setattr(gh_settings, "accounts_file", path)
    monkeypatch.setattr(acc, "_stamp", None)
    monkeypatch.setattr(acc, "_accounts", {})
    return path


class _FakeResponse:
    def __init__(self, status_code, payload=None, text=None):
        self.status_code = status_code
        self._payload = payload
        self.text = text if text is not None else json.dumps(payload or {})

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


@pytest.fixture
def fake_github(monkeypatch):
    """Stub httpx.AsyncClient. The test sets ["response"] (the POST's) and inspects
    ["calls"] (POSTs only). The idempotency pre-check's GETs answer from ["gets"]
    (url-suffix -> response; anything else 404s, which makes the pre-check a no-op)
    and are recorded in ["gets_seen"]."""
    state = {"response": _FakeResponse(200, {}), "calls": [], "gets": {}, "gets_seen": []}

    class _FakeClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, headers=None):
            state["gets_seen"].append(url)
            path = url.split("?")[0]
            for suffix, resp in state["gets"].items():
                if path.endswith(suffix):
                    return resp
            return _FakeResponse(404, {"message": "Not Found"})

        async def post(self, url, headers=None, json=None):
            state["calls"].append({"url": url, "headers": headers or {}, "body": json or {}})
            return state["response"]

    monkeypatch.setattr(gh.httpx, "AsyncClient", _FakeClient)
    return state


def _approve(body, key="test-gh-key"):
    headers = {"x-api-key": key} if key is not None else {}
    return client.post("/approve", json=body, headers=headers)


# --------------------------------------------------------------------------- #
# URL parsing
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("url", [
    "https://github.com/octo/repo/pull/123",
    "https://github.com/octo/repo/pull/123/",
    "https://www.github.com/octo/repo/pull/123",
    "http://github.com/octo/repo/pull/123",
    "https://github.com/octo/repo/pull/123/files",                  # copied mid-review
    "https://github.com/octo/repo/pull/123/files?w=1",
    "https://github.com/octo/repo/pull/123#discussion_r99",
    "  https://github.com/octo/repo/pull/123  ",                    # pasted with whitespace
])
def test_parse_pr_url_accepts_real_world_shapes(url):
    pr = gh.parse_pr_url(url)
    assert (pr.owner, pr.repo, pr.number) == ("octo", "repo", 123)
    assert pr.slug == "octo/repo#123"


def test_parse_pr_url_keeps_dots_and_dashes_in_repo_name():
    pr = gh.parse_pr_url("https://github.com/my-org/my.repo-name/pull/7")
    assert (pr.owner, pr.repo, pr.number) == ("my-org", "my.repo-name", 7)


@pytest.mark.parametrize("url", [
    "https://github.com/octo/repo/issues/123",     # an issue, not a PR
    "https://github.com/octo/repo",
    "https://gitlab.com/octo/repo/pull/123",       # wrong host
    "https://github.com/octo/repo/pull/abc",
    "not a url",
    "",
])
def test_parse_pr_url_rejects_everything_else(url):
    with pytest.raises(gh.InvalidPRUrl):
        gh.parse_pr_url(url)


# --------------------------------------------------------------------------- #
# accounts file
# --------------------------------------------------------------------------- #

def test_lookup_is_case_insensitive_like_github_logins():
    assert acc.get_account("alice").pat == "ghp_alice_token"
    assert acc.get_account("ALICE").pat == "ghp_alice_token"
    assert acc.get_account("bob-dev").username == "Bob-Dev"   # original casing preserved
    assert acc.get_account("nobody") is None


def test_repr_never_leaks_the_token():
    text = repr(acc.get_account("alice"))
    assert "ghp_alice_token" not in text
    assert "redacted" in text


def test_known_usernames_lists_names_not_tokens():
    names = acc.known_usernames()
    assert names == ["Bob-Dev", "alice"]
    assert not any("ghp_" in n for n in names)


def test_file_is_reread_after_it_changes_on_disk(accounts_file):
    assert acc.get_account("alice").pat == "ghp_alice_token"
    accounts_file.write_text(
        "accounts:\n  - username: alice\n    pat: ghp_rotated\n", encoding="utf-8"
    )
    # Rotating a PAT must take effect without a code change or a restart hook.
    assert acc.get_account("alice").pat == "ghp_rotated"


@pytest.mark.parametrize("bad, expect", [
    ("accounts:\n  - username: alice\n", "missing 'pat'"),
    ("accounts:\n  - pat: ghp_x\n", "missing 'username'"),
    ("accounts: not-a-list\n", "must be a list"),
    ("something_else: 1\n", "top-level 'accounts:' list"),
])
def test_malformed_config_raises_with_a_useful_message(accounts_file, bad, expect):
    accounts_file.write_text(bad, encoding="utf-8")
    with pytest.raises(acc.AccountsConfigError) as e:
        acc.get_account("alice")
    assert expect in str(e.value)


def test_duplicate_username_takes_the_last_entry(accounts_file):
    # The way you hit this is pasting a rotated token beside the old one.
    accounts_file.write_text(
        "accounts:\n"
        "  - username: alice\n    pat: ghp_old\n"
        "  - username: alice\n    pat: ghp_new\n",
        encoding="utf-8",
    )
    assert acc.get_account("alice").pat == "ghp_new"


def test_missing_accounts_file_is_a_config_error_not_a_missing_account(accounts_file):
    accounts_file.unlink()
    with pytest.raises(acc.AccountsConfigError):
        acc.get_account("alice")


# --------------------------------------------------------------------------- #
# auth
# --------------------------------------------------------------------------- #

def test_missing_api_key_header_is_rejected():
    r = _approve({"url": "https://github.com/o/r/pull/1", "username": "alice"}, key=None)
    assert r.status_code == 401
    assert r.json()["reason"] == "unauthorized"


def test_wrong_api_key_is_rejected():
    r = _approve({"url": "https://github.com/o/r/pull/1", "username": "alice"}, key="nope")
    assert r.status_code == 401


def test_endpoint_fails_closed_when_no_key_is_configured(monkeypatch):
    # An unset GH_API_KEY must DISABLE the endpoint, not open it — the digest's
    # _require_api_key fails open, and that would be wrong here.
    monkeypatch.setattr(gh_settings, "api_key", "")
    r = _approve({"url": "https://github.com/o/r/pull/1", "username": "alice"}, key=None)
    assert r.status_code == 500
    assert r.json()["reason"] == "config_error"


# --------------------------------------------------------------------------- #
# request validation
# --------------------------------------------------------------------------- #

def test_unknown_username_is_404_and_lists_the_configured_names(fake_github):
    r = _approve({"url": "https://github.com/o/r/pull/1", "username": "carol"})
    assert r.status_code == 404
    payload = r.json()
    assert payload["reason"] == "unknown_account"
    assert payload["known_usernames"] == ["Bob-Dev", "alice"]
    assert fake_github["calls"] == []          # never reached GitHub


def test_bad_pr_url_is_400_and_does_not_call_github(fake_github):
    r = _approve({"url": "https://github.com/o/r/issues/1", "username": "alice"})
    assert r.status_code == 400
    assert r.json()["reason"] == "invalid_url"
    assert fake_github["calls"] == []


# --------------------------------------------------------------------------- #
# self-approval - the most likely failure for a multi-account tool
# --------------------------------------------------------------------------- #

# Verbatim shape of GitHub's refusal when the PAT's owner authored the PR.
SELF_APPROVAL_422 = {
    "message": "Unprocessable Entity",
    "errors": ["Can not approve your own pull request"],
    "documentation_url": "https://docs.github.com/rest/pulls/reviews",
    "status": "422",
}


def test_self_approval_is_409_with_an_actionable_message(fake_github):
    fake_github["response"] = _FakeResponse(422, SELF_APPROVAL_422)
    r = _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    assert r.status_code == 409
    payload = r.json()
    assert payload["reason"] == "self_approval"
    # Names the account that failed and says what to do instead, rather than
    # relaying GitHub's bare "Unprocessable Entity".
    assert "alice" in payload["error"]
    assert "own PR" in payload["error"]
    assert "different account" in payload["error"]
    assert payload["pr"] == "octo/repo#5"


def test_self_approval_is_not_confused_with_other_422s(fake_github):
    fake_github["response"] = _FakeResponse(422, {
        "message": "Unprocessable Entity",
        "errors": ["Reviews may only be created on open pull requests"],
    })
    r = _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    assert r.status_code == 422
    assert r.json()["reason"] == "unprocessable"


def test_self_approval_wording_variants_still_classify(fake_github):
    # GitHub has changed "Can not" -> "Cannot" before; match on the stable part.
    fake_github["response"] = _FakeResponse(422, {
        "message": "Unprocessable Entity",
        "errors": [{"message": "Cannot approve your own pull request"}],
    })
    r = _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    assert r.status_code == 409
    assert r.json()["reason"] == "self_approval"


# --------------------------------------------------------------------------- #
# other GitHub failures
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("status, payload, reason, http", [
    (401, {"message": "Bad credentials"}, "bad_token", 502),
    (403, {"message": "Resource not accessible by personal access token"}, "forbidden", 502),
    (404, {"message": "Not Found"}, "not_found", 404),
    (429, {"message": "Too many requests"}, "rate_limited", 429),
    (500, {"message": "Server Error"}, "github_error", 502),
])
def test_github_errors_map_to_sensible_statuses(fake_github, status, payload, reason, http):
    fake_github["response"] = _FakeResponse(status, payload)
    r = _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    assert r.status_code == http
    assert r.json()["reason"] == reason


def test_network_failure_is_504_not_a_crash(monkeypatch):
    class _Boom:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, *a, **kw):
            raise httpx.ConnectError("dns went away")

        async def post(self, *a, **kw):
            raise httpx.ConnectError("dns went away")

    monkeypatch.setattr(gh.httpx, "AsyncClient", _Boom)
    r = _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    assert r.status_code == 504
    assert r.json()["reason"] == "network"


# --------------------------------------------------------------------------- #
# the happy path
# --------------------------------------------------------------------------- #

APPROVED_200 = {
    "id": 987654,
    "html_url": "https://github.com/octo/repo/pull/5#pullrequestreview-987654",
    "state": "APPROVED",
    "user": {"login": "alice"},
}


def test_approval_sends_the_right_request(fake_github):
    fake_github["response"] = _FakeResponse(200, APPROVED_200)
    r = _approve({
        "url": "https://github.com/octo/repo/pull/5/files",
        "username": "ALICE",
        "comment": "LGTM",
    })
    assert r.status_code == 200
    call = fake_github["calls"][0]
    assert call["url"] == "https://api.github.com/repos/octo/repo/pulls/5/reviews"
    assert call["body"] == {"event": "APPROVE", "body": "LGTM"}
    assert call["headers"]["Authorization"] == "Bearer ghp_alice_token"
    assert call["headers"]["X-GitHub-Api-Version"] == "2022-11-28"


def test_approval_without_a_comment_omits_the_body(fake_github):
    fake_github["response"] = _FakeResponse(200, APPROVED_200)
    _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    assert fake_github["calls"][0]["body"] == {"event": "APPROVE"}


def test_response_reports_the_review_and_both_identities(fake_github):
    # `username` is the config key asked for; `reviewer` is who GitHub actually
    # attributed the review to. They diverge when an entry holds someone else's PAT.
    fake_github["response"] = _FakeResponse(200, {**APPROVED_200, "user": {"login": "alice-alt"}})
    r = _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    payload = r.json()
    assert payload["ok"] is True
    assert payload["username"] == "alice"
    assert payload["reviewer"] == "alice-alt"
    assert payload["review_id"] == 987654
    assert payload["review_url"].endswith("#pullrequestreview-987654")
    assert payload["pr"] == "octo/repo#5"


def test_health_reports_config_state_without_leaking_tokens():
    body = client.get("/health").json()
    assert body == {"ok": True, "accounts": 2, "config_ok": True,
                    "config_error": None, "auth_configured": True}


def test_health_reports_a_broken_config_instead_of_500ing(accounts_file):
    accounts_file.write_text("accounts: nope\n", encoding="utf-8")
    body = client.get("/health").json()
    assert body["config_ok"] is False
    assert body["accounts"] == 0


# --------------------------------------------------------------------------- #
# idempotency (2026-10-13): a retried request must not post a second review
# --------------------------------------------------------------------------- #

def _existing_review(login="alice", commit="abc123", rid=111):
    return {"id": rid, "state": "APPROVED", "user": {"login": login}, "commit_id": commit,
            "html_url": f"https://github.com/octo/repo/pull/5#pullrequestreview-{rid}"}


def _precheck(fake_github, *, login="alice", head="abc123", reviews=()):
    fake_github["gets"] = {
        "/user": _FakeResponse(200, {"login": login}),
        "/pulls/5": _FakeResponse(200, {"head": {"sha": head}}),
        "/pulls/5/reviews": _FakeResponse(200, list(reviews)),
    }


def test_already_approved_on_the_current_head_does_not_post_again(fake_github):
    _precheck(fake_github, reviews=[_existing_review()])
    fake_github["response"] = _FakeResponse(200, APPROVED_200)   # must NOT be reached
    r = _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    assert r.status_code == 200
    payload = r.json()
    assert payload["ok"] is True
    assert payload["reason"] == "already_approved"
    assert payload["review_id"] == 111
    assert payload["review_url"].endswith("#pullrequestreview-111")
    assert payload["reviewer"] == "alice"
    assert fake_github["calls"] == []


def test_precheck_uses_the_tokens_real_login_not_the_config_key(fake_github):
    # The config entry is "alice" but the PAT belongs to alice-alt: her review counts.
    _precheck(fake_github, login="alice-alt", reviews=[_existing_review(login="alice-alt")])
    r = _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    assert r.json()["reason"] == "already_approved"
    assert r.json()["reviewer"] == "alice-alt"
    assert fake_github["calls"] == []


def test_a_stale_approval_on_an_older_head_is_re_approved(fake_github):
    _precheck(fake_github, head="new999", reviews=[_existing_review(commit="abc123")])
    fake_github["response"] = _FakeResponse(200, APPROVED_200)
    r = _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    assert r.status_code == 200
    assert "reason" not in r.json()
    assert len(fake_github["calls"]) == 1


def test_someone_elses_approval_does_not_count(fake_github):
    _precheck(fake_github, reviews=[_existing_review(login="bob")])
    fake_github["response"] = _FakeResponse(200, APPROVED_200)
    _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    assert len(fake_github["calls"]) == 1


def test_a_failed_precheck_falls_through_to_the_post(fake_github):
    fake_github["gets"] = {"/user": _FakeResponse(500, {"message": "boom"})}
    fake_github["response"] = _FakeResponse(200, APPROVED_200)
    r = _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    assert r.status_code == 200 and "reason" not in r.json()
    assert len(fake_github["calls"]) == 1


def test_precheck_reads_user_pr_and_reviews_with_the_same_token(fake_github):
    _precheck(fake_github)
    fake_github["response"] = _FakeResponse(200, APPROVED_200)
    _approve({"url": "https://github.com/octo/repo/pull/5", "username": "alice"})
    seen = [u.split("?")[0] for u in fake_github["gets_seen"]]
    assert seen == [
        "https://api.github.com/user",
        "https://api.github.com/repos/octo/repo/pulls/5",
        "https://api.github.com/repos/octo/repo/pulls/5/reviews",
    ]
