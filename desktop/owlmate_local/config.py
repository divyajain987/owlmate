"""Where things live and how email is sent. Paths and mail settings can be overridden with
environment variables; mail settings are normally kept in desktop/config.env (not in git)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DESKTOP_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = DESKTOP_DIR.parent


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines; blank lines and # comments are ignored. Values may be in quotes."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


@dataclass(frozen=True)
class SmtpSettings:
    host: str = ""
    port: int = 587
    username: str = ""
    password: str = field(default="", repr=False)  # never shown in logs or errors
    sender: str = ""
    security: str = "starttls"  # starttls | ssl | none (none only for localhost)

    @property
    def configured(self) -> bool:
        return bool(self.host and self.sender)

    @classmethod
    def from_values(cls, v: dict[str, str]) -> "SmtpSettings":
        try:
            port = int(v.get("OWLMATE_SMTP_PORT") or 587)
        except ValueError:
            port = 587
        username = v.get("OWLMATE_SMTP_USER", "")
        return cls(
            host=v.get("OWLMATE_SMTP_HOST", ""),
            port=port,
            username=username,
            password=v.get("OWLMATE_SMTP_PASSWORD", ""),
            sender=v.get("OWLMATE_SMTP_FROM", "") or username,
            security=(v.get("OWLMATE_SMTP_SECURITY") or "starttls").lower(),
        )


@dataclass(frozen=True)
class WhatsAppSettings:
    """WhatsApp through Twilio. Off unless all three are set in config.env."""

    account_sid: str = ""
    auth_token: str = field(default="", repr=False)  # never shown in logs or errors
    from_number: str = ""  # like whatsapp:+14155238886

    @property
    def configured(self) -> bool:
        return bool(self.account_sid and self.auth_token and self.from_number)

    @classmethod
    def from_values(cls, v: dict[str, str]) -> "WhatsAppSettings":
        return cls(
            account_sid=v.get("OWLMATE_TWILIO_SID", ""),
            auth_token=v.get("OWLMATE_TWILIO_TOKEN", ""),
            from_number=v.get("OWLMATE_TWILIO_WHATSAPP_FROM", ""),
        )


@dataclass(frozen=True)
class AiSettings:
    """The Claude API, used only when the owner presses "Add to knowledge base". Off until a key is set in
    config.env. The key is never shown, logged or sent anywhere except to Anthropic."""

    api_key: str = field(default="", repr=False)
    model: str = "claude-sonnet-5-6"
    max_pages: int = 40  # most pages sent in one go, so one click can't cost a lot
    # Read uploaded papers and worksheets without waiting for the button (owner uploads, and parents who agreed
    # to it). The questions still wait for the owner's approval. Off in tests; on from config.env unless switched off.
    auto_read: bool = False
    auto_read_delay: int = 60  # seconds to wait after an upload, so every page of one paper has arrived

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @classmethod
    def from_values(cls, v: dict[str, str]) -> "AiSettings":
        try:
            pages = int(v.get("OWLMATE_AI_MAX_PAGES") or 40)
        except ValueError:
            pages = 40
        try:
            delay = int(v.get("OWLMATE_AUTO_READ_DELAY") or 60)
        except ValueError:
            delay = 60
        return cls(
            api_key=v.get("OWLMATE_ANTHROPIC_KEY", "").strip(),
            model=(v.get("OWLMATE_ANTHROPIC_MODEL") or "claude-sonnet-5-6").strip(),
            max_pages=min(max(pages, 1), 100),
            auto_read=(v.get("OWLMATE_AUTO_READ") or "1").strip().lower() not in ("0", "no", "off", "false"),
            auto_read_delay=min(max(delay, 0), 3600),
        )


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    schema_path: Path
    db_path: Path
    backup_dir: Path
    ui_dir: Path = DESKTOP_DIR / "ui" / "out"  # the built screens (npm run build in desktop/ui)
    library_dir: Path = DESKTOP_DIR / "var" / "library"  # uploaded books and papers (never in git)
    max_upload_bytes: int = 60 * 1024 * 1024
    smtp: SmtpSettings = field(default_factory=SmtpSettings)
    whatsapp: WhatsAppSettings = field(default_factory=WhatsAppSettings)
    ai: AiSettings = field(default_factory=AiSettings)
    # Questions the owner approved from uploaded papers. Same layout as data/, but kept here, outside git,
    # because they are made from other people's papers. The bank reads both.
    kb_dir: Path = DESKTOP_DIR / "var" / "knowledge"
    # The address put in "snooze or turn off" links in reminders. Links only open from a phone if this
    # address can be reached from the phone (see desktop/README.md, "Reminders").
    public_url: str = "http://127.0.0.1:8765"
    secret_path: Path = DESKTOP_DIR / "var" / "secret.key"  # signs those links; made on first use

    @classmethod
    def from_env(cls) -> "Settings":
        var_dir = Path(os.environ.get("OWLMATE_VAR_DIR", DESKTOP_DIR / "var"))
        data_dir = Path(os.environ.get("OWLMATE_DATA_DIR", REPO_DIR / "data"))
        values = read_env_file(Path(os.environ.get("OWLMATE_CONFIG", DESKTOP_DIR / "config.env")))
        values.update({k: v for k, v in os.environ.items() if k.startswith(("OWLMATE_SMTP_", "OWLMATE_TWILIO_", "OWLMATE_PUBLIC_", "OWLMATE_ANTHROPIC_", "OWLMATE_AI_"))})
        return cls(
            data_dir=data_dir,
            schema_path=Path(
                os.environ.get("OWLMATE_SCHEMA", data_dir / "schemas" / "question.schema.json")
            ),
            db_path=Path(os.environ.get("OWLMATE_DB", var_dir / "owlmate.db")),
            backup_dir=Path(os.environ.get("OWLMATE_BACKUP_DIR", var_dir / "backups")),
            ui_dir=Path(os.environ.get("OWLMATE_UI_DIR", DESKTOP_DIR / "ui" / "out")),
            library_dir=Path(os.environ.get("OWLMATE_LIBRARY_DIR", var_dir / "library")),
            smtp=SmtpSettings.from_values(values),
            whatsapp=WhatsAppSettings.from_values(values),
            ai=AiSettings.from_values(values),
            kb_dir=Path(os.environ.get("OWLMATE_KB_DIR", var_dir / "knowledge")),
            public_url=(values.get("OWLMATE_PUBLIC_URL") or "http://127.0.0.1:8765").rstrip("/"),
            secret_path=Path(os.environ.get("OWLMATE_SECRET_FILE", var_dir / "secret.key")),
        )
