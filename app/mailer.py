"""In-house transactional email over SMTP (Phase 2) — no third-party email API.

Sends via the configured SMTP server (a mailbox + app password is fine at this scale) using
stdlib smtplib, run in a thread so it doesn't block the async loop. Used for magic-link login
emails and weekly-PDF delivery.

`_build_message` is pure (header/body/attachment assembly) and unit-tested; `send_email` is the
thin async I/O wrapper. If SMTP isn't configured, `send_email` returns False without raising so
the auth flow can fall back to logging the magic link for local/dev testing.
"""
from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.config import settings

log = logging.getLogger(__name__)


def _build_message(
    to: str, subject: str, html: str, *,
    sender: str, text: str | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None,
) -> EmailMessage:
    """Assemble a multipart email (plain-text + HTML alternative, optional attachments).
    `attachments` items are (filename, bytes, mime_subtype) e.g. ("weekly.pdf", b, "pdf")."""
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text or "This email needs an HTML-capable client to view.")
    msg.add_alternative(html, subtype="html")
    for filename, data, subtype in attachments or []:
        msg.add_attachment(data, maintype="application", subtype=subtype, filename=filename)
    return msg


def _send_blocking(msg: EmailMessage) -> None:
    host, port = settings.smtp_host, settings.smtp_port
    if port == 465:  # implicit SSL
        with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=30) as s:
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password or "")
            s.send_message(msg)
    else:            # plain / STARTTLS
        with smtplib.SMTP(host, port, timeout=30) as s:
            if settings.smtp_starttls:
                s.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password or "")
            s.send_message(msg)


async def send_email(
    to: str, subject: str, html: str, *,
    text: str | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None,
) -> bool:
    """Send one email via SMTP in a worker thread. Returns True on success, False if SMTP isn't
    configured or the send failed (logged) — callers should treat False as "not delivered"
    (e.g. fall back to logging a magic link in dev)."""
    if not (settings.smtp_host and settings.email_from):
        log.info("SMTP not configured (smtp_host/email_from); skipping email to %s", to)
        return False
    msg = _build_message(to, subject, html, sender=settings.email_from,
                         text=text, attachments=attachments)
    try:
        await asyncio.to_thread(_send_blocking, msg)
        return True
    except Exception as e:  # noqa: BLE001 - never let an email failure crash the request
        log.warning("email send to %s failed: %s", to, e)
        return False
