"""Report server configuration without returning credentials."""

import os
from pathlib import Path

from apps.backend.account_mail import reset_origin


def calendar_configured(business_slug: str) -> bool:
    calendar = os.getenv("GOOGLE_CALENDAR_ID", "").strip()
    token = Path(os.getenv("GOOGLE_CALENDAR_TOKEN_FILE") or ".local/calendar-token.json")
    return (business_slug == os.getenv("DESKLINE_BUSINESS_SLUG", "").strip()
            and bool(calendar) and calendar.lower() != "primary"
            and (bool(os.getenv("GOOGLE_CALENDAR_TOKEN_B64", "").strip())
                 or (Path(__file__).resolve().parents[2] / token).is_file()))


def password_email_mode() -> str:
    if reset_origin() is None:
        return "unavailable"
    return "smtp" if os.getenv("AUTH_SMTP_HOST") else "development_outbox"
