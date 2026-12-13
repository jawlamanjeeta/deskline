"""Authorize a dedicated Google Calendar using local desktop OAuth."""

import argparse
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"
DEFAULT_TOKEN = ".local/calendar-token.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=Path, default=Path(".local/calendar-client.json"))
    parser.add_argument("--token", type=Path, default=Path(DEFAULT_TOKEN))
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    if not args.client.is_file():
        parser.error("Save the Desktop OAuth JSON at .local/calendar-client.json first.")
    if args.token.exists() and not args.replace:
        parser.error("A token already exists. Use --replace to reauthorize it.")
    flow = InstalledAppFlow.from_client_secrets_file(str(args.client), [CALENDAR_SCOPE])
    credentials = flow.run_local_server(host="127.0.0.1", port=0, prompt="consent")
    if not credentials.refresh_token:
        parser.error("Google did not return an offline refresh token.")
    args.token.parent.mkdir(parents=True, exist_ok=True)
    args.token.write_text(credentials.to_json(), encoding="utf-8")
    print("Calendar authorization saved locally.")


if __name__ == "__main__":
    main()
