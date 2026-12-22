from datetime import UTC, datetime, timedelta

import jwt

AUDIENCE = "deskline-workspace-voice"
HEADER = "X-Deskline-Voice-Scope"
ROOM_PREFIX = "deskline-workspace-"


def issue_voice_scope(key: str, room: str, business: str) -> str:
    return jwt.encode({
        "aud": AUDIENCE, "room": room, "sub": business,
        "exp": datetime.now(UTC) + timedelta(hours=1), "save_transcript": True,
    }, key, algorithm="HS256")


def verify_voice_scope(token: str, key: str, *, room: str | None = None, require_transcript_consent: bool = False) -> str:
    claims = jwt.decode(token, key, algorithms=["HS256"], audience=AUDIENCE,
                        options={"require": ["exp", "sub", "room"]})
    signed_room = claims["room"]
    if not isinstance(signed_room, str) or not signed_room.startswith(ROOM_PREFIX):
        raise jwt.InvalidTokenError("Invalid voice room.")
    if room is not None and signed_room != room:
        raise jwt.InvalidTokenError("Invalid voice room.")
    if require_transcript_consent and claims.get("save_transcript") is not True:
        raise jwt.InvalidTokenError("Transcript consent is required.")
    return claims["sub"]
