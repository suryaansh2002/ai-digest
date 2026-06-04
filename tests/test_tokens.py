"""Hermetic tests for signed magic-link / bind tokens. Pass an explicit secret + now so
no env or clock is involved."""
import pytest

from app.tokens import LOGIN, TG_BIND, TokenError, make_token, verify_token

S = "unit-test-secret"


def test_round_trip_returns_subject():
    t = make_token(LOGIN, "a@x.com", 600, secret=S, now=1000)
    assert verify_token(t, LOGIN, secret=S, now=1000) == "a@x.com"


def test_rejects_wrong_purpose():
    t = make_token(LOGIN, "a@x.com", 600, secret=S, now=1000)
    with pytest.raises(TokenError):
        verify_token(t, TG_BIND, secret=S, now=1000)


def test_rejects_tampered_signature():
    t = make_token(LOGIN, "a@x.com", 600, secret=S, now=1000)
    body, _sig = t.split(".")
    forged = body + ".AAAA"
    with pytest.raises(TokenError):
        verify_token(forged, LOGIN, secret=S, now=1000)


def test_rejects_wrong_secret():
    t = make_token(LOGIN, "a@x.com", 600, secret=S, now=1000)
    with pytest.raises(TokenError):
        verify_token(t, LOGIN, secret="other-secret", now=1000)


def test_rejects_expired():
    t = make_token(LOGIN, "a@x.com", 600, secret=S, now=1000)
    with pytest.raises(TokenError):
        verify_token(t, LOGIN, secret=S, now=2000)  # 1000 past the 600s ttl


def test_rejects_malformed():
    with pytest.raises(TokenError):
        verify_token("not-a-token", LOGIN, secret=S, now=1000)


def test_subject_cannot_be_changed_without_resigning():
    # swapping the payload for a different email invalidates the signature
    good = make_token(LOGIN, "a@x.com", 600, secret=S, now=1000)
    evil_body = make_token(LOGIN, "attacker@x.com", 600, secret=S, now=1000).split(".")[0]
    forged = evil_body + "." + good.split(".")[1]
    with pytest.raises(TokenError):
        verify_token(forged, LOGIN, secret=S, now=1000)
