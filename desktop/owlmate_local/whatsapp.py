"""Send a WhatsApp message through Twilio. Off unless the three Twilio settings are in config.env.

Not tried against a real Twilio account yet: the tests use a stand-in. WhatsApp only lets a business
message someone first with a template Meta has approved, or inside Twilio's sandbox after the person has
joined it, so setting this up takes a few steps (desktop/README.md, "Reminders").
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Protocol

from .config import WhatsAppSettings


class NotifyError(Exception):
    """A message could not be sent. The text is safe to show: it never includes the token."""


class WhatsApp(Protocol):
    @property
    def configured(self) -> bool: ...

    def send(self, to_phone: str, body: str) -> None: ...


class TwilioWhatsApp:
    def __init__(self, settings: WhatsAppSettings) -> None:
        self.settings = settings

    @property
    def configured(self) -> bool:
        return self.settings.configured

    def send(self, to_phone: str, body: str) -> None:
        s = self.settings
        if not s.configured:
            raise NotifyError("WhatsApp isn't set up yet. See desktop/README.md, 'Reminders'.")
        url = f"https://api.twilio.com/2010-04-01/Accounts/{urllib.parse.quote(s.account_sid)}/Messages.json"
        data = urllib.parse.urlencode({
            "From": s.from_number if s.from_number.startswith("whatsapp:") else f"whatsapp:{s.from_number}",
            "To": f"whatsapp:{to_phone}",
            "Body": body,
        }).encode()
        auth = base64.b64encode(f"{s.account_sid}:{s.auth_token}".encode()).decode()
        req = urllib.request.Request(url, data=data, headers={"Authorization": f"Basic {auth}"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 (fixed https address)
                resp.read()
        except urllib.error.HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode()).get("message", "")
            except Exception:  # noqa: BLE001
                detail = ""
            raise NotifyError(f"WhatsApp refused the message ({exc.code}). {detail}".strip()) from None
        except (urllib.error.URLError, OSError) as exc:
            raise NotifyError(f"Couldn't reach WhatsApp ({type(exc).__name__}).") from None
