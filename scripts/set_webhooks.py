"""Register the Telegram webhook for all three co-hosted bots at the merged service.

After the consolidated app is deployed on Render, each bot's webhook must point at its
own path on the ONE public URL:

    digest  ->  {BASE}/telegram/webhook
    dsa     ->  {BASE}/dsa/telegram/webhook
    todo    ->  {BASE}/todo/telegram/webhook

Each setWebhook call also registers the bot's `secret_token`; the app rejects any webhook
POST whose `X-Telegram-Bot-Api-Secret-Token` header doesn't match. Those secrets MUST be the
same values configured on Render (digest: TELEGRAM_WEBHOOK_SECRET, dsa: DSA_TELEGRAM_WEBHOOK_SECRET,
todo: TODO_TELEGRAM_WEBHOOK_SECRET).

Usage:
    python scripts/set_webhooks.py [BASE_URL]      # default: $WEBHOOK_BASE_URL or the Render URL

Credentials are read from the process environment first; for convenience when run locally,
missing values fall back to the legacy per-bot .env files (.env, tele-dsa/.env, to-do/.env).
Tokens/secrets are never printed.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parent.parent
DEFAULT_BASE = os.getenv("WEBHOOK_BASE_URL", "https://ai-digest-ahn5.onrender.com")


def _load_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


# Per-bot .env fallbacks (only used when an env var is absent in the process).
_FALLBACK = {
    "digest": _load_env_file(REPO / ".env"),
    "dsa": _load_env_file(REPO / "tele-dsa" / ".env"),
    "todo": _load_env_file(REPO / "to-do" / ".env"),
}

# (label, path, token env var, secret env var, fallback file key, fallback token key, fallback secret key)
BOTS = [
    ("digest", "/telegram/webhook",
     "TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET",
     "digest", "TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET"),
    ("dsa", "/dsa/telegram/webhook",
     "DSA_TELEGRAM_BOT_TOKEN", "DSA_TELEGRAM_WEBHOOK_SECRET",
     "dsa", "TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET"),
    ("todo", "/todo/telegram/webhook",
     "TODO_TELEGRAM_BOT_TOKEN", "TODO_TELEGRAM_WEBHOOK_SECRET",
     "todo", "TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET"),
]


def _resolve(env_var: str, fb_file: str, fb_key: str) -> str:
    return os.getenv(env_var) or _FALLBACK.get(fb_file, {}).get(fb_key, "")


def main() -> int:
    base = (sys.argv[1] if len(sys.argv) > 1 else DEFAULT_BASE).rstrip("/")
    print(f"Setting webhooks against base: {base}\n")
    failures = 0
    for label, path, tok_var, sec_var, fb_file, fb_tok, fb_sec in BOTS:
        token = _resolve(tok_var, fb_file, fb_tok)
        secret = _resolve(sec_var, fb_file, fb_sec)
        if not token:
            print(f"  [{label}] SKIP — no token ({tok_var} unset and no fallback)")
            failures += 1
            continue
        if not secret:
            print(f"  [{label}] SKIP — no webhook secret ({sec_var} unset and no fallback)")
            failures += 1
            continue
        url = f"{base}{path}"
        payload = {
            "url": url,
            "secret_token": secret,
            "drop_pending_updates": True,
            "allowed_updates": ["message", "edited_message", "callback_query"],
        }
        try:
            resp = httpx.post(f"https://api.telegram.org/bot{token}/setWebhook",
                              json=payload, timeout=20)
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            print(f"  [{label}] ERROR calling Telegram: {exc}")
            failures += 1
            continue
        if data.get("ok"):
            print(f"  [{label}] OK -> {url}")
        else:
            print(f"  [{label}] FAILED: {data.get('description')}")
            failures += 1
    print("\nDone." if not failures else f"\nDone with {failures} issue(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
