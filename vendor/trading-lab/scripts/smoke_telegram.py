"""Phase 0 smoke test for the Telegram bot token.

1. Message your bot once from your phone (any text, e.g. /start).
2. Run without arguments to list the chat IDs found via getUpdates.
3. Run with --send <chat_id> to send a test message to that chat.
4. Put your chat ID in TRADING_TELEGRAM_ALLOWED_CHAT_IDS in .env.

Usage:
    python scripts/smoke_telegram.py
    python scripts/smoke_telegram.py --send 123456789
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lab.config import NY, load_env, require_env  # noqa: E402

API = "https://api.telegram.org/bot{token}/{method}"


def call(token: str, method: str, **params) -> dict:
    # The token is part of the URL; never let it reach logs or exception text.
    try:
        resp = requests.post(API.format(token=token, method=method), json=params, timeout=20)
    except requests.RequestException as exc:
        raise SystemExit(f"{method}: network error ({type(exc).__name__})") from None
    body = resp.json() if resp.content else {}
    if not body.get("ok"):
        raise SystemExit(f"{method} failed: HTTP {resp.status_code} {body.get('description', '')}")
    return body["result"]


def list_chats(token: str) -> None:
    me = call(token, "getMe")
    print(f"Bot: @{me['username']} (id {me['id']})")
    updates = call(token, "getUpdates", timeout=0, allowed_updates=["message", "callback_query"])
    chats: dict[int, dict] = {}
    for u in updates:
        msg = u.get("message") or (u.get("callback_query") or {}).get("message")
        if msg:
            chats[msg["chat"]["id"]] = {"chat": msg["chat"], "from": msg.get("from", {}), "text": msg.get("text", "")}
    if not chats:
        print("No chats found. Send your bot a message from your phone, then re-run.")
        print("(getUpdates only returns messages from the last 24h that no other poller has consumed.)")
        return
    print("Chats found:")
    for chat_id, info in chats.items():
        c, f = info["chat"], info["from"]
        who = c.get("title") or " ".join(x for x in [f.get("first_name"), f.get("last_name")] if x) or "?"
        user = f"@{f['username']}" if f.get("username") else ""
        print(f"  chat_id={chat_id}  type={c['type']}  {who} {user}  last text: {info['text'][:40]!r}")
    print("\nSet TRADING_TELEGRAM_ALLOWED_CHAT_IDS in .env to your chat_id, then test with --send <chat_id>.")


def send_test(token: str, chat_id: str) -> None:
    if chat_id.strip() == token.split(":", 1)[0]:
        raise SystemExit(
            "That chat ID is the bot's own ID (the part of the token before ':'). "
            "Message the bot from your phone and run without --send to get YOUR chat_id."
        )
    now = datetime.now(NY)
    text = f"trading-lab smoke test OK\n{now:%Y-%m-%d %H:%M %Z}"
    result = call(token, "sendMessage", chat_id=chat_id, text=text)
    print(f"Sent message_id={result['message_id']} to chat_id={chat_id}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--send", metavar="CHAT_ID", help="send a test message to this chat ID")
    args = parser.parse_args()

    load_env()
    token = require_env("TRADING_TELEGRAM_BOT_TOKEN")
    if args.send:
        send_test(token, args.send)
    else:
        list_chats(token)
    return 0


if __name__ == "__main__":
    sys.exit(main())
