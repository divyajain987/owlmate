"""Send email through the SMTP mailbox the user configured in desktop/config.env."""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

from .config import SmtpSettings

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class MailError(Exception):
    """The email could not be sent. The message is safe to show: it never includes passwords."""


class Mailer(Protocol):
    @property
    def configured(self) -> bool: ...

    def send(self, to: str, subject: str, body: str) -> None: ...


class SmtpMailer:
    def __init__(self, settings: SmtpSettings) -> None:
        self.settings = settings

    @property
    def configured(self) -> bool:
        s = self.settings
        if not s.configured:
            return False
        if s.security not in {"starttls", "ssl", "none"}:
            return False
        # Never send a login over an unencrypted connection to another machine.
        return s.security != "none" or s.host in LOCAL_HOSTS

    def send(self, to: str, subject: str, body: str) -> None:
        s = self.settings
        if not self.configured:
            raise MailError("Email isn't set up yet. See desktop/README.md, 'Email setup'.")
        msg = EmailMessage()
        msg["From"] = s.sender
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            context = ssl.create_default_context()
            if s.security == "ssl":
                server: smtplib.SMTP = smtplib.SMTP_SSL(s.host, s.port, timeout=15, context=context)
            else:
                server = smtplib.SMTP(s.host, s.port, timeout=15)
            with server:
                if s.security == "starttls":
                    server.starttls(context=context)
                if s.username:
                    server.login(s.username, s.password)
                server.send_message(msg)
        except smtplib.SMTPAuthenticationError as exc:
            raise MailError("The mail server refused the login. Check the user name and app password in config.env.") from exc
        except (smtplib.SMTPException, OSError) as exc:
            # Only the exception type: its text can echo server details we don't want on screen.
            raise MailError(f"Couldn't send the email ({type(exc).__name__}). Check the mail settings in config.env.") from exc
