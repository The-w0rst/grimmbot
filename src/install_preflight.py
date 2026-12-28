"""Optional read-only Discord REST preflight; never logs or returns tokens."""
from dataclasses import dataclass
import re

import requests

BASE = "https://discord.com/api/v10"
PRESENCES = (1 << 12) | (1 << 13)
MEMBERS = (1 << 14) | (1 << 15)
MESSAGE_CONTENT = (1 << 18) | (1 << 19)


@dataclass(frozen=True)
class Check:
    valid: bool
    identity: str
    application_id: str
    messages: tuple
    portal_flags: int | None = None

    @property
    def grants(self):
        """Observed app flags; unknown fields never imply authorization."""
        return {name: (None if self.portal_flags is None else bool(self.portal_flags & mask))
                for name, mask in (("message_content", MESSAGE_CONTENT), ("members", MEMBERS), ("presences", PRESENCES))}


def discord_read(session, token, endpoint):
    response = session.get(
        BASE + endpoint, headers={"Authorization": "Bot " + token},
        timeout=10, allow_redirects=False,
    )
    if response.status_code == 401:
        raise ValueError("Discord rejected the token. Reset it in the Developer Portal.")
    if not 200 <= response.status_code < 300:
        raise ValueError(f"Discord returned HTTP {response.status_code}; no login was attempted.")
    return response.json()


def clean_label(value):
    return re.sub(r"[\x00-\x1f\x7f]", "", str(value))[:80]


def check_token(token, expected_id="", members=False, presences=False):
    if not token:
        return Check(False, "", "", ("Missing bot token.",))
    try:
        with requests.Session() as session:
            session.trust_env = False
            me = discord_read(session, token, "/users/@me")
            if not me.get("bot"):
                return Check(False, "", "", ("This credential is not a Discord bot token.",))
            name = clean_label(str(me.get("username", "Bot")).replace(token, "[redacted]"))
            app = discord_read(session, token, "/oauth2/applications/@me")
            app_id = str(app.get("id") or "")
            if not app_id.isdigit():
                return Check(False, name, "", ("Could not verify the application ID.",))
            if expected_id and expected_id != app_id:
                return Check(False, name, app_id, ("Token does not match the supplied application ID.",))
            flags = app.get("flags")
            notes = []
            if type(flags) is not int or flags < 0:
                flags = None
                notes.append("Intent flags unavailable; Portal approval could not be verified. Check the Bot settings manually.")
            else:
                if not flags & MESSAGE_CONTENT:
                    notes.append("Enable Message Content Intent in the Developer Portal.")
                if members and not flags & MEMBERS:
                    notes.append("Enable Server Members Intent in the Developer Portal or disable it locally.")
                if presences and not flags & PRESENCES:
                    notes.append("Enable Presence Intent for Curse's optional online-member scenes or disable it locally.")
            # Unknown flags are not a successful preflight. The wizard can
            # still explicitly save-only; do not claim Gateway readiness.
            return Check(not notes, name, app_id, tuple(notes), flags)
    except ValueError as exc:
        # Only our fixed HTTP status messages are emitted; no response body or keys.
        message = str(exc)
        if not message.startswith(("Discord rejected", "Discord returned")):
            message = "Discord returned an unreadable response."
        return Check(False, "", "", (message,))
    except (requests.RequestException, OSError, TypeError):
        return Check(False, "", "", ("Could not reach Discord. Check your network and try again.",))
