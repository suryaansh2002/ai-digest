"""Signed, expiring tokens for magic-link login and the Telegram-bind handshake (Phase 2).

Stdlib-only (HMAC-SHA256) — no extra dependency. Format: `<b64url(payload)>.<b64url(sig)>`,
payload = {"p": purpose, "sub": subject, "exp": unix_ts}. Stateless: nothing is stored
server-side; validity is the signature + expiry. Two purposes:
  - "login"   : magic-link email login; sub = account email.
  - "tg_bind" : Telegram /start deep-link; sub = account email (the chat_id comes from the
                Telegram update at bind time, so it can't be forged into the link).

The secret is settings.auth_secret (falls back to api_key); tests pass `secret=` directly.
`now=` is injectable so expiry is unit-testable without sleeping.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from app.config import settings

LOGIN = "login"
TG_BIND = "tg_bind"
SESSION = "session"
LOGIN_TTL = 30 * 60          # 30 min — magic link
TG_BIND_TTL = 24 * 60 * 60   # 24 h — connect-Telegram link
SESSION_TTL = 30 * 24 * 60 * 60  # 30 days — web session (issued after magic-link verify)


class TokenError(ValueError):
    """Malformed, mis-purposed, tampered, or expired token."""


def _secret(secret: str | None) -> bytes:
    s = secret or settings.auth_secret or settings.api_key
    if not s:
        raise TokenError("no signing secret configured (set AUTH_SECRET)")
    return s.encode()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(body: str, secret: str | None) -> str:
    return _b64(hmac.new(_secret(secret), body.encode(), hashlib.sha256).digest())


def make_token(purpose: str, sub: str, ttl_seconds: int, *,
               secret: str | None = None, now: int | None = None) -> str:
    issued = int(now if now is not None else time.time())
    payload = {"p": purpose, "sub": sub, "exp": issued + ttl_seconds}
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    return f"{body}.{_sign(body, secret)}"


def verify_token(token: str, purpose: str, *,
                 secret: str | None = None, now: int | None = None) -> str:
    """Return the token's subject if it is well-formed, correctly signed, of the expected
    purpose, and unexpired; otherwise raise TokenError."""
    try:
        body, sig = token.split(".")
    except (ValueError, AttributeError):
        raise TokenError("malformed token")
    if not hmac.compare_digest(sig, _sign(body, secret)):
        raise TokenError("bad signature")
    try:
        payload = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError):
        raise TokenError("undecodable payload")
    if payload.get("p") != purpose:
        raise TokenError(f"wrong purpose: {payload.get('p')!r} != {purpose!r}")
    when = int(now if now is not None else time.time())
    if int(payload.get("exp", 0)) < when:
        raise TokenError("expired")
    return payload["sub"]


# Convenience wrappers for the three flows.
def make_login_token(email: str, **kw) -> str:
    return make_token(LOGIN, email, LOGIN_TTL, **kw)


def make_bind_token(email: str, **kw) -> str:
    return make_token(TG_BIND, email, TG_BIND_TTL, **kw)


def make_session_token(email: str, **kw) -> str:
    return make_token(SESSION, email, SESSION_TTL, **kw)
