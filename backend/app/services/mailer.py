"""Send approved emails over SMTP (works with Gmail / Google Workspace using an
app password, Outlook, or any transactional email provider's SMTP relay)."""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from ..core.config import settings


class MailError(Exception):
    """Sending failed; the message is safe to show to users."""


def send(to_address: str, subject: str, body: str, in_reply_to: str | None = None) -> str:
    """Send a plain-text email. Returns its Message-ID (used to match replies)."""
    if not settings.smtp_enabled:
        raise MailError("Email sending is not configured (set SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD)")
    sender = settings.sender_address
    msg = EmailMessage()
    msg["From"] = formataddr((settings.smtp_from_name, sender)) if settings.smtp_from_name else sender
    msg["To"] = to_address
    msg["Subject"] = subject
    domain = sender.split("@")[-1] if "@" in sender else None
    msg["Message-ID"] = make_msgid(domain=domain)
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body)

    context = ssl.create_default_context()
    try:
        if settings.smtp_port == 465:
            with smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, context=context, timeout=30
            ) as smtp:
                smtp.login(settings.smtp_username, settings.smtp_password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
                smtp.starttls(context=context)
                smtp.login(settings.smtp_username, settings.smtp_password)
                smtp.send_message(msg)
    except smtplib.SMTPAuthenticationError as exc:
        raise MailError("The email server rejected the SMTP username or password") from exc
    except smtplib.SMTPRecipientsRefused as exc:
        raise MailError(f"The email server refused the address {to_address}") from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise MailError(f"Could not send the email: {exc.__class__.__name__}") from exc
    return msg["Message-ID"]
