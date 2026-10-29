"""Web Push sending. Failures are reported, never raised: a notification is always optional."""
import json
import logging
from dataclasses import dataclass

from pywebpush import WebPushException, webpush

from ..config import Settings

log = logging.getLogger("pocket.push")


@dataclass(frozen=True)
class Subscription:
    id: str
    endpoint: str
    p256dh: str
    auth: str


def is_gone(status_code: int | None) -> bool:
    """404/410 mean the browser dropped the subscription for good; delete it."""
    return status_code in (404, 410)


def send_one(settings: Settings, sub: Subscription, payload: dict) -> str:
    """Returns 'sent', 'gone' (delete this subscription) or 'failed'."""
    if not settings.vapid_private_key:
        return "failed"
    try:
        webpush(
            subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
            data=json.dumps(payload),
            vapid_private_key=settings.vapid_private_key,
            vapid_claims={"sub": settings.vapid_subject},
            ttl=6 * 3600,
            timeout=8,
        )
        return "sent"
    except WebPushException as e:
        status = getattr(e.response, "status_code", None)
        log.warning("push failed (%s)", status)
        return "gone" if is_gone(status) else "failed"
    except Exception:  # noqa: BLE001  (network, bad key, anything: never let a push break the caller)
        log.warning("push failed (unexpected)")
        return "failed"
