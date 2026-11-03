"""Push notifications for mini-games: a partner played their score, or it is your turn."""

from ..config import Settings
from .notify import push_to_users
from .supabase_admin import Admin


def _name(admin: Admin, user_id: str) -> str:
    rows = admin.get("profiles", select="display_name", id=f"eq.{user_id}")
    return rows[0]["display_name"] if rows else "Your partner"


def _game_name(admin: Admin, game_key: str) -> str:
    rows = admin.get("games", select="name", key=f"eq.{game_key}")
    return rows[0]["name"] if rows else "a game"


def _others(admin: Admin, room_id: str, user_id: str) -> list[str]:
    members = admin.get("room_members", select="user_id", room_id=f"eq.{room_id}")
    return [m["user_id"] for m in members if m["user_id"] != user_id]


def _payload(title: str, body: str) -> dict:
    return {"title": title, "body": body, "url": "/", "tag": "game-turn"}


def notify_game_event(settings: Settings, admin: Admin, table: str, event: str, record: dict, old: dict | None) -> int:
    """Handles Database Webhook rows for game_scores and game_sessions. Returns how many pushes were sent."""
    if table == "game_scores" and event == "INSERT":
        sessions = admin.get("game_sessions", select="game_key,status", id=f"eq.{record.get('session_id')}")
        if not sessions:
            return 0
        scorer = record["user_id"]
        game = _game_name(admin, sessions[0]["game_key"])
        name = _name(admin, scorer)
        if sessions[0]["status"] == "finished":
            body = f"{name} finished the round. See who won."
        else:
            body = f"{name} played. Your turn to beat it."
        return push_to_users(settings, admin, _others(admin, record["room_id"], scorer), _payload(game, body))
    if table == "game_sessions" and event == "UPDATE":
        if record.get("status") == "finished" and (old or {}).get("status") == "active":
            # A turn game ended on someone's move: tell the other player how it ended.
            last_by = (record.get("state") or {}).get("last_by")
            if not last_by:
                return 0
            name = _name(admin, last_by)
            body = f"{name} won. Good game!" if record.get("winner") else "It's a draw. Good game!"
            game = _game_name(admin, record["game_key"])
            return push_to_users(settings, admin, _others(admin, record["room_id"], last_by), _payload(game, body))
        mover = record.get("turn_user")
        if record.get("status") != "active" or not mover or mover == (old or {}).get("turn_user"):
            return 0
        others = _others(admin, record["room_id"], mover)
        name = _name(admin, others[0]) if others else "Your partner"
        game = _game_name(admin, record["game_key"])
        return push_to_users(settings, admin, [mover], _payload(game, f"{name} made a move. Your turn."))
    return 0
