"""Send password reset mail through SMTP or an explicit local development outbox."""

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

logger = logging.getLogger("deskline.accounts")
ROOT = Path(__file__).resolve().parents[2]


def reset_origin() -> str | None:
    value = os.getenv("DESKLINE_PUBLIC_ORIGIN", "http://127.0.0.1:3000").rstrip("/")
    url = urlsplit(value)
    if not url.hostname or url.path or url.query or url.fragment or url.username or url.password:
        return None
    loopback = url.hostname in {"localhost", "127.0.0.1", "::1"}
    if os.getenv("AUTH_SMTP_HOST") and os.getenv("AUTH_SMTP_FROM"):
        return value if url.scheme == "https" or (url.scheme == "http" and loopback) else None
    if os.getenv("AUTH_LOCAL_OUTBOX") == "1" and loopback and url.scheme in {"http", "https"}:
        return value
    return None


def send_password_reset(email: str, origin: str, token: str) -> None:
    message = EmailMessage()
    message["From"] = os.getenv("AUTH_SMTP_FROM") or "Deskline <deskline@localhost>"
    message["To"] = email
    message["Subject"] = "Reset your Deskline password"
    message.set_content(
        f"Set a new password for your Deskline account:\n\n{origin}/reset-password#token={token}\n\n"
        "This link expires in 30 minutes and can be used once. "
        "If you did not ask for a password reset, you can ignore this message."
    )
    try:
        host = os.getenv("AUTH_SMTP_HOST")
        if host:
            with smtplib.SMTP(host, int(os.getenv("AUTH_SMTP_PORT", "587")), timeout=10) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                if username := os.getenv("AUTH_SMTP_USERNAME"):
                    smtp.login(username, os.getenv("AUTH_SMTP_PASSWORD", ""))
                smtp.send_message(message)
        else:
            outbox = ROOT / ".local" / "account-mail"
            outbox.mkdir(parents=True, exist_ok=True)
            (outbox / f"{uuid4().hex}.eml").write_bytes(message.as_bytes())
    except (OSError, ValueError, smtplib.SMTPException) as exc:
        logger.error("Password reset delivery failed (%s).", type(exc).__name__)
