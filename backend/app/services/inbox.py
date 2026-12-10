"""Detect replies and bounces for emails sent through OutreachOS (IMAP).

A reply is any inbox message whose In-Reply-To / References headers contain the
Message-ID we sent with. A bounce is a delivery-failure notice that quotes that
Message-ID. Messages are read with BODY.PEEK so nothing is marked as read.
"""

from __future__ import annotations

import email
import imaplib
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..core.config import settings
from ..models import utcnow

log = logging.getLogger(__name__)

LOOKBACK_DAYS = 45
MAX_MESSAGES = 500
BOUNCE_SENDER = re.compile(r"(mailer-daemon|postmaster|mail delivery)", re.I)
MESSAGE_ID = re.compile(r"<[^<>\s]+>")


class InboxError(Exception):
    """Checking the inbox failed; the message is safe to show to users."""


@dataclass
class InboxResult:
    checked: int
    replied: int
    bounced: int


def _ids(header_value: str | None) -> set[str]:
    return set(MESSAGE_ID.findall(header_value or ""))


def match_messages(
    raw_messages: list[tuple[bytes, bytes | None]], sent: dict[str, models.OutreachEmail]
) -> tuple[list[tuple[models.OutreachEmail, datetime | None]], list[models.OutreachEmail]]:
    """Pure matching step (tested without a mail server). Each raw message is
    (header bytes, body bytes or None). Returns (replies with time, bounces)."""
    replies, bounces = [], []
    for headers, body in raw_messages:
        msg = email.message_from_bytes(headers)
        sender = msg.get("From", "")
        if BOUNCE_SENDER.search(sender):
            quoted = _ids((body or b"").decode("utf-8", errors="replace"))
            bounces.extend(sent[i] for i in quoted if i in sent)
            continue
        refs = _ids(msg.get("In-Reply-To")) | _ids(msg.get("References"))
        hits = [sent[i] for i in refs if i in sent]
        if not hits:
            continue
        try:
            at = parsedate_to_datetime(msg.get("Date", ""))
            at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            at = None
        replies.extend((hit, at) for hit in hits)
    return replies, bounces


def _fetch(since: datetime) -> list[tuple[bytes, bytes | None]]:
    user = settings.imap_username or settings.smtp_username
    password = settings.imap_password or settings.smtp_password
    out: list[tuple[bytes, bytes | None]] = []
    try:
        with imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port, timeout=30) as imap:
            imap.login(user, password)
            imap.select("INBOX", readonly=True)
            status, data = imap.search(None, "SINCE", since.strftime("%d-%b-%Y"))
            if status != "OK":
                raise InboxError("The mail server refused the search")
            ids = data[0].split()[-MAX_MESSAGES:]
            for num in ids:
                status, parts = imap.fetch(
                    num, "(BODY.PEEK[HEADER.FIELDS (FROM DATE IN-REPLY-TO REFERENCES MESSAGE-ID)])"
                )
                if status != "OK" or not parts or not isinstance(parts[0], tuple):
                    continue
                headers = parts[0][1]
                body = None
                if BOUNCE_SENDER.search(email.message_from_bytes(headers).get("From", "")):
                    status, body_parts = imap.fetch(num, "(BODY.PEEK[TEXT]<0.60000>)")
                    if status == "OK" and body_parts and isinstance(body_parts[0], tuple):
                        body = body_parts[0][1]
                out.append((headers, body))
    except imaplib.IMAP4.error as exc:
        raise InboxError(f"The mail server rejected the IMAP login or command: {exc}") from exc
    except OSError as exc:
        raise InboxError(f"Could not reach the mail server: {exc.__class__.__name__}") from exc
    return out


def check_replies(db: Session) -> InboxResult:
    if not settings.imap_enabled:
        raise InboxError("Reply detection is not configured (set IMAP_HOST and mail credentials)")
    open_emails = db.scalars(
        select(models.OutreachEmail).where(
            models.OutreachEmail.status == "sent", models.OutreachEmail.message_id.is_not(None)
        )
    ).all()
    if not open_emails:
        return InboxResult(checked=0, replied=0, bounced=0)
    sent = {e.message_id: e for e in open_emails}
    oldest = min((e.sent_at for e in open_emails if e.sent_at), default=utcnow())
    since = max(oldest - timedelta(days=1), utcnow() - timedelta(days=LOOKBACK_DAYS))
    raw = _fetch(since)
    replies, bounces = match_messages(raw, sent)

    replied = bounced = 0
    for e in bounces:
        if e.status == "sent":
            e.status, e.outcome_at = "bounced", utcnow()
            bounced += 1
    for e, at in replies:
        if e.status == "sent":
            e.status, e.outcome_at = "replied", at or utcnow()
            replied += 1
    db.commit()
    return InboxResult(checked=len(raw), replied=replied, bounced=bounced)
